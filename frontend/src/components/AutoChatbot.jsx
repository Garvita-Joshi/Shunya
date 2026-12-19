import React, { useEffect, useMemo, useRef, useState } from 'react'
import {
  CheckCircle2,
  KeyRound,
  Mic,
  MicOff,
  Send,
  Sparkles,
  Volume2,
  VolumeX,
  AlertTriangle,
  X,
  ShieldAlert,
} from 'lucide-react'
import { fetchChatbotStatus, sendChatbotCommand } from '../api'

export default function AutoChatbot({
  liveSessionId = null,
  liveProblem = null,
  fallbackProblem = null,
  fallbackAssignments = null,
  liveMode = 'lexicographic',
  timeLimitSeconds = 8.0,
  onChatbotExecuted,
}) {
  const activeProblem = liveProblem || fallbackProblem
  const [isOpen, setIsOpen] = useState(false)
  const [messages, setMessages] = useState([
    {
      id: 'welcome',
      role: 'assistant',
      text: 'Namaste! I am Shunya Auto Copilot for urgent Live-Event Reallocation & Diplomacy. Tell or speak any sudden change — guest cancellation, broken table/heater, relation conflict, walk-in, or business/rishta pairing!',
      actions: [],
    },
  ])
  const [inputText, setInputText] = useState('')
  const [sending, setSending] = useState(false)
  const [serverKeyConfigured, setServerKeyConfigured] = useState(false)
  const [customApiKey, setCustomApiKey] = useState(() => {
    try {
      return window.localStorage.getItem('shunya_copilot_api_key') || ''
    } catch {
      return ''
    }
  })
  const [showKeyBox, setShowKeyBox] = useState(false)
  const [voiceSpeakEnabled, setVoiceSpeakEnabled] = useState(false)

  // Web Speech API (Speech-to-Text) state
  const [listening, setListening] = useState(false)
  const [voiceError, setVoiceError] = useState(null)
  const recognitionRef = useRef(null)
  const scrollEndRef = useRef(null)

  const speechSupported =
    typeof window !== 'undefined' &&
    Boolean(window.SpeechRecognition || window.webkitSpeechRecognition)

  useEffect(() => {
    fetchChatbotStatus()
      .then((res) => setServerKeyConfigured(Boolean(res?.server_api_key_configured)))
      .catch(() => {})
  }, [])

  useEffect(() => {
    try {
      if (customApiKey.trim()) {
        window.localStorage.setItem('shunya_copilot_api_key', customApiKey.trim())
      } else {
        window.localStorage.removeItem('shunya_copilot_api_key')
      }
    } catch {
      // ignore storage errors
    }
  }, [customApiKey])

  useEffect(() => {
    scrollEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isOpen])

  useEffect(() => {
    return () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop()
        } catch {
          // ignore
        }
      }
    }
  }, [])

  const quickExamples = useMemo(() => {
    const active = (activeProblem?.guests || []).filter((g) => !g.cancelled)
    const g1 = active[0]?.name || 'Aarav'
    const g2 = active[1]?.name || 'Priya'
    const g3 = active[2]?.name || 'Kabir'
    const heaterTbl =
      (activeProblem?.tables || []).find((t) => t.near_heater && t.available)?.id ||
      activeProblem?.tables?.[0]?.id ||
      1
    return [
      { label: `Where is ${g1}?`, text: `Where is ${g1} sitting?` },
      { label: `Cancel ${g1}`, text: `${g1} is not coming, cancel` },
      { label: `Table ${heaterTbl} heater off`, text: `Table ${heaterTbl} heater is broken` },
      {
        label: `Diplomacy: ${g2} + ${g3}`,
        text: `Seat ${g2} and ${g3} together for business deal`,
      },
      {
        label: `Conflict: ${g1} ≠ ${g2}`,
        text: `Relation between ${g1} and ${g2} is not the same, cannot allocate together`,
      },
    ]
  }, [activeProblem])

  const speakReply = (text) => {
    if (!voiceSpeakEnabled || typeof window === 'undefined' || !window.speechSynthesis) return
    try {
      window.speechSynthesis.cancel()
      const utter = new SpeechSynthesisUtterance(text)
      utter.lang = 'en-IN'
      utter.rate = 1.02
      window.speechSynthesis.speak(utter)
    } catch {
      // ignore speech synthesis issues
    }
  }

  const toggleVoiceRecording = () => {
    setVoiceError(null)
    if (!speechSupported) {
      setVoiceError('Voice recognition requires Chrome, Edge, or Safari with SpeechRecognition enabled.')
      return
    }
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop()
      setListening(false)
      return
    }

    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition
    const rec = new SpeechRec()
    rec.lang = 'en-IN'
    rec.interimResults = true
    rec.continuous = false
    rec.maxAlternatives = 1

    const startingBase = inputText.trim()
    rec.onstart = () => setListening(true)
    rec.onresult = (event) => {
      let transcript = ''
      for (let i = 0; i < event.results.length; i += 1) {
        transcript += event.results[i][0].transcript
      }
      const combined = startingBase ? `${startingBase} ${transcript.trim()}` : transcript.trim()
      setInputText(combined)
    }
    rec.onerror = (event) => {
      setListening(false)
      if (event.error === 'not-allowed') {
        setVoiceError('Microphone access denied. Allow mic permissions in your browser.')
      } else if (event.error !== 'aborted') {
        setVoiceError(`Voice capture error: ${event.error}`)
      }
    }
    rec.onend = () => {
      setListening(false)
    }

    recognitionRef.current = rec
    try {
      rec.start()
    } catch (err) {
      setListening(false)
      setVoiceError(err.message || 'Could not start voice capture.')
    }
  }

  const handleSubmit = async (explicitText = null) => {
    const text = (explicitText !== null ? explicitText : inputText).trim()
    if (!text || sending) return

    if (listening && recognitionRef.current) {
      try {
        recognitionRef.current.stop()
      } catch {
        // ignore
      }
      setListening(false)
    }

    const userMsg = { id: `u-${Date.now()}`, role: 'user', text }
    setMessages((prev) => [...prev, userMsg])
    if (explicitText === null) setInputText('')
    setSending(true)

    try {
      const res = await sendChatbotCommand({
        message: text,
        sessionId: liveSessionId,
        problem: liveSessionId ? null : activeProblem,
        assignments: liveSessionId ? null : fallbackAssignments,
        mode: liveMode,
        timeLimitSeconds,
        apiKey: customApiKey.trim() || null,
      })

      const replyParts = []
      if (res.assistant_reply) replyParts.push(res.assistant_reply)
      if (res.ambiguities?.length) {
        replyParts.push(res.ambiguities.join(' '))
      }

      const botMsg = {
        id: `a-${Date.now()}`,
        role: 'assistant',
        text: replyParts.join(' ') || 'Processed command.',
        provider: res.provider_used,
        fallbackNote: res.llm_fallback_note || null,
        actions: res.action_results || [],
        ambiguities: res.ambiguities || [],
      }
      setMessages((prev) => [...prev, botMsg])
      speakReply(botMsg.text)

      if (onChatbotExecuted) {
        onChatbotExecuted(res)
      }
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          role: 'assistant',
          text: `Could not execute command: ${err.message}`,
          isError: true,
          actions: [],
        },
      ])
    } finally {
      setSending(false)
    }
  }

  return (
    <>
      {/* Background-Removed Jaipur Auto-Rickshaw Floating Launcher */}
      {!isOpen && (
        <button
          type="button"
          onClick={() => setIsOpen(true)}
          aria-label="Open Shunya Auto Live Reallocation Copilot"
          className="group fixed bottom-5 right-5 z-50 flex flex-col items-end gap-1.5 cursor-pointer focus:outline-none"
        >
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[#d97706]/50 bg-[#7a1837] px-3 py-1 text-[11px] font-bold text-[#fff8ee] shadow-lg transition group-hover:scale-105">
            <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
            Live Auto Copilot · Voice &amp; Text
          </span>
          <img
            src="/jaipur/auto-chatbot.png"
            alt="Shunya Jaipur Auto Chatbot"
            className="h-24 w-auto select-none transition-transform duration-200 group-hover:-translate-y-1 group-hover:scale-105 drop-shadow-[0_12px_18px_rgba(75,16,36,0.38)]"
          />
        </button>
      )}

      {/* Open Chatbot Drawer */}
      {isOpen && (
        <section
          aria-label="Auto Copilot Dynamic Reallocation Chat"
          className="fixed bottom-4 right-4 z-50 flex w-[410px] max-w-[calc(100vw-1.5rem)] max-h-[82vh] flex-col overflow-hidden rounded-2xl border-2 border-[#8e2948]/35 bg-[#fffaf5] shadow-[0_24px_60px_-15px_rgba(75,16,36,0.45)]"
        >
          {/* Header featuring background-removed Auto PNG */}
          <div className="flex items-center justify-between gap-2 border-b border-[#e5cab7] bg-gradient-to-r from-[#7a1837] via-[#9f1d45] to-[#b84725] px-4 py-3 text-[#fff9f2]">
            <div className="flex items-center gap-2.5 min-w-0">
              <img
                src="/jaipur/auto-chatbot.png"
                alt="Auto Copilot"
                className="h-11 w-auto shrink-0 drop-shadow-[0_3px_6px_rgba(0,0,0,0.35)]"
              />
              <div className="min-w-0">
                <div className="flex items-center gap-1.5">
                  <h3 className="font-royal text-sm font-bold leading-tight truncate">
                    Auto Copilot · Live Reallocation
                  </h3>
                </div>
                <p className="text-[10px] text-[#fde6c8] truncate">
                  {serverKeyConfigured || customApiKey.trim()
                    ? 'LLM + CP-SAT Atomic Engine Active'
                    : 'Smart Hinglish/English Engine (Add API key optional)'}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-1 shrink-0">
              <button
                type="button"
                onClick={() => setVoiceSpeakEnabled((v) => !v)}
                title={voiceSpeakEnabled ? 'Mute voice replies' : 'Read replies aloud'}
                className="rounded-lg p-1.5 hover:bg-white/15 transition cursor-pointer"
              >
                {voiceSpeakEnabled ? (
                  <Volume2 className="h-4 w-4 text-[#fde68a]" />
                ) : (
                  <VolumeX className="h-4 w-4 text-white/75" />
                )}
              </button>
              <button
                type="button"
                onClick={() => setShowKeyBox((v) => !v)}
                title="Configure Gemini / OpenAI API key"
                className={`rounded-lg p-1.5 transition cursor-pointer ${
                  customApiKey.trim() || serverKeyConfigured
                    ? 'bg-emerald-500/25 text-emerald-100'
                    : 'hover:bg-white/15 text-[#fde68a]'
                }`}
              >
                <KeyRound className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => setIsOpen(false)}
                title="Minimize chatbot"
                className="rounded-lg p-1.5 hover:bg-white/15 transition cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* Optional API Key Bar */}
          {showKeyBox && (
            <div className="border-b border-[#efdccb] bg-[#fdf3eb] px-3.5 py-2.5 text-[11px] space-y-1.5">
              <div className="flex items-center justify-between">
                <span className="font-bold text-[#7a1837]">
                  Optional Gemini (AIza... / AQ....) or OpenAI (sk-...) API Key
                </span>
                {customApiKey.trim() && (
                  <button
                    type="button"
                    onClick={() => setCustomApiKey('')}
                    className="text-[10px] font-semibold text-red-700 hover:underline cursor-pointer"
                  >
                    Clear
                  </button>
                )}
              </div>
              <input
                type="password"
                value={customApiKey}
                onChange={(e) => setCustomApiKey(e.target.value)}
                placeholder={
                  serverKeyConfigured
                    ? 'Server env key configured (or override here)'
                    : 'Paste API key here for LLM parsing (local fallback active even without key)'
                }
                className="w-full rounded-lg border border-[#dfbfa8] bg-white px-2.5 py-1.5 font-mono text-[11px] text-slate-900 focus:border-[#9f1d45] focus:outline-none"
              />
            </div>
          )}

          {/* Quick Urgent Command Chips */}
          <div className="border-b border-[#f0ded0] bg-[#fff5ed] px-3 py-2">
            <div className="mb-1 text-[10px] font-bold uppercase tracking-wider text-[#8e2948]">
              Quick Live Commands
            </div>
            <div className="flex flex-wrap gap-1.5">
              {quickExamples.map((ex) => (
                <button
                  key={ex.label}
                  type="button"
                  disabled={sending}
                  onClick={() => handleSubmit(ex.text)}
                  className="rounded-full border border-[#8e2948]/25 bg-white px-2.5 py-0.5 text-[10px] font-semibold text-[#5c1630] hover:bg-[#fdf0f5] disabled:opacity-50 cursor-pointer transition"
                >
                  {ex.label}
                </button>
              ))}
            </div>
          </div>

          {/* Chat Feed */}
          <div className="flex-1 overflow-y-auto px-3.5 py-3 space-y-3 bg-[#fffdfb] min-h-[220px] max-h-[340px]">
            {messages.map((m) => (
              <div
                key={m.id}
                className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}
              >
                <div
                  className={`max-w-[88%] rounded-2xl px-3.5 py-2 text-xs leading-relaxed shadow-2xs ${
                    m.role === 'user'
                      ? 'bg-[#7a1837] text-[#fffaf2] rounded-br-sm'
                      : m.isError
                        ? 'border border-red-200 bg-red-50 text-red-900 rounded-bl-sm'
                        : 'border border-[#e6cbb8] bg-[#fff8f1] text-[#3b1521] rounded-bl-sm'
                  }`}
                >
                  <p className="whitespace-pre-line">{m.text}</p>

                  {m.fallbackNote && (
                    <p className="mt-1 text-[10px] text-amber-700">{m.fallbackNote}</p>
                  )}

                  {m.actions && m.actions.length > 0 && (
                    <div className="mt-2 space-y-1 border-t border-[#e8d5c5] pt-1.5">
                      {m.actions.map((act, idx) => (
                        <div
                          key={`${m.id}-act-${idx}`}
                          className={`flex items-start gap-1.5 rounded-lg px-2 py-1 text-[10px] ${
                            act.committed
                              ? 'bg-emerald-50 text-emerald-900 border border-emerald-200'
                              : 'bg-red-50 text-red-900 border border-red-200'
                          }`}
                        >
                          {act.committed ? (
                            <CheckCircle2 className="h-3 w-3 shrink-0 mt-0.5 text-emerald-600" />
                          ) : (
                            <AlertTriangle className="h-3 w-3 shrink-0 mt-0.5 text-red-600" />
                          )}
                          <div>
                            <span className="font-mono font-bold">{act.event_type}</span>:{' '}
                            <span>{act.message}</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}

                  {m.provider && (
                    <div className="mt-1 text-[9px] font-mono uppercase tracking-wider text-[#9c786c]">
                      Engine: {m.provider}
                    </div>
                  )}
                </div>
              </div>
            ))}
            {sending && (
              <div className="flex items-center gap-1.5 text-[11px] text-[#7a1837] font-medium">
                <Sparkles className="h-3.5 w-3.5 animate-spin" />
                Running CP-SAT live reallocation...
              </div>
            )}
            <div ref={scrollEndRef} />
          </div>

          {/* Voice / Microphone Error */}
          {voiceError && (
            <div className="border-t border-amber-200 bg-amber-50 px-3 py-1.5 text-[10px] text-amber-900 flex items-center gap-1.5">
              <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-amber-600" />
              <span>{voiceError}</span>
            </div>
          )}

          {/* Voice + Text Input Bar */}
          <form
            onSubmit={(e) => {
              e.preventDefault()
              handleSubmit()
            }}
            className="border-t border-[#e5cab7] bg-[#fff5ed] p-2.5 flex items-center gap-2"
          >
            <button
              type="button"
              onClick={toggleVoiceRecording}
              title={listening ? 'Stop voice recording' : 'Speak live command (Speech-to-Text)'}
              className={`shrink-0 rounded-xl p-2.5 transition cursor-pointer border ${
                listening
                  ? 'bg-red-600 text-white border-red-700 animate-pulse shadow-sm'
                  : 'bg-white text-[#7a1837] border-[#dfbfa8] hover:bg-[#fdf0f5]'
              }`}
            >
              {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
            </button>

            <input
              type="text"
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              placeholder={
                listening
                  ? 'Listening (English / Hinglish)... speak now'
                  : 'Type or speak: "Aarav nahi aa raha" or "Seat A & B for deal"'
              }
              className="min-w-0 flex-1 rounded-xl border border-[#dfbfa8] bg-white px-3 py-2 text-xs text-slate-900 placeholder:text-[#9f7d72] focus:border-[#9f1d45] focus:outline-none"
            />

            <button
              type="submit"
              disabled={sending || !inputText.trim()}
              title="Send urgent command"
              className="shrink-0 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c96228] p-2.5 text-white shadow-xs hover:brightness-105 disabled:opacity-40 transition cursor-pointer"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </section>
      )}
    </>
  )
}
