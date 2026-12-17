# Social Relationship Graph Design (Phase 4A)

## 1. Problem Statement & Motivation

In Phase 1 and Phase 2, Shunya modelled interpersonal relationships using two coarse mechanisms:
- **Equivalence classes (`family_id`)**: every guest belonged to at most one nuclear family group (`family_split = 100`).
- **Binary conflict lists (`Guest.conflicts`)**: hard exclusion rules preventing two feuding guests from sharing a table.

Real Indian weddings involve nuanced **cross-family social networks**: college batchmates belonging to different families, work colleagues, extended cousins, and soft interpersonal friction (*"prefer not to sit together"* vs. *"strictly refuse to share a table"*). Modelling this as a **sparse weighted undirected graph** $G = (V, E, w)$ lets both OR-Tools CP-SAT and Greedy optimise genuine social harmony without sacrificing mandatory constraints.

---

## 2. Graph Representation & Why Sparse Adjacency / Edge Lists Are Used

### 2.1 Node & Edge Definitions
- **Vertices ($V$)**: Active (non-cancelled) guests, $|V| = n$.
- **Edges ($E$)**: Organiser-confirmed social relationships (`RelationshipEdge`) and named social circles (`RelationshipGroup` in `src/shaadi_solver/relationships.py`).
- **Ethical Guardrail**: Shunya **never** auto-infers personal dislikes or relationships from surnames or metadata. Every edge in `SeatingProblem.relationships` is explicitly declared or confirmed by the organiser.

| Relationship Type | Default Signed Weight | Solver Treatment |
|---|---:|---|
| `immediate_family` | `+10` | Soft reward (suppressed if already sharing `family_id` when `family_split > 0`) |
| `close_friends` | `+8` | Soft reward for sitting at the same table |
| `extended_family` | `+6` | Soft reward for sitting at the same table |
| `colleagues` | `+4` | Soft reward for sitting at the same table |
| `acquaintances` | `+2` | Soft reward for sitting at the same table |
| `neutral` | `0` | Zero objective impact (no solver variables generated) |
| `prefer_to_avoid` | `-5` | Soft penalty if seated at the same table |
| `strong_dislike` | `-10` | Soft penalty if seated at the same table |
| `strict_conflict` | Hard (`H4`) | Mandatory separation: $x_{a,t} + x_{b,t} \le 1 \;\forall t$ |

### 2.2 Sparse vs. Dense Representation
For $n = 400$ guests, a dense $n \times n$ matrix has $\binom{400}{2} = 79{,}800$ unordered pairs (and $79{,}800 \times 44 \approx 3.51\times 10^6$ guest-pair-table triples). In practice, each guest has explicit cross-family ties with $k \ll n$ other guests ($|E| \approx 200\text{--}300$, density $< 0.5\%$).

`build_sparse_relationship_graph()` in `src/shaadi_solver/relationships.py` normalises all inputs in $O(|E| + \sum_g |M_g|^2)$ time into:
1. **Canonical Edge List (`list[ResolvedRelationship]`)** keyed by `(min(a, b), max(a, b))` — eliminates symmetric duplicates `(101, 105)` vs. `(105, 101)` and self-loops.
2. **Sparse Adjacency Map (`dict[int, dict[int, ResolvedRelationship]]`)** — enables $O(\deg(i))$ lookup during Greedy table scoring and WHY explanations.

### 2.3 Precedence & Anti-Double-Counting Rules
1. **Safety Precedence**: A `strict_conflict` edge is never downgraded by a duplicate soft edge on the same pair.
2. **Specificity Precedence**: Explicit pairwise edges override `RelationshipGroup` expansions on the same pair.
3. **Family Double-Count Prevention**: When guests $a$ and $b$ share the same non-null `family_id`, `weights.family_split > 0`, and $w_{a,b} > 0$, `effective_objective_weight` is set to `0` (`superseded_by_family_group = True`) so intra-family cohesion is not penalised twice via both `family_split` and `relationships`. Negative intra-family edges ($w_{a,b} < 0$) and `strict_conflict` remain 100% active.

---

## 3. Non-Negative Sparse CP-SAT Formulation

Let $x_{i,t} \in \{0, 1\}$ indicate whether active guest $i$ sits at eligible table $t \in E(i)$, and let $W_{a,b} = w^{\text{eff}}_{a,b} \cdot \text{relationship\_scale}$.

To keep all CP-SAT objective coefficients **strictly positive** (preventing negative trivial domain lower bounds during branch-and-cut):

1. **Positive Relationship ($W_{a,b} > 0$, $(a,b) \in E^+$)**:
   Introduce **one** Boolean separation variable $d_{a,b} \in \{0, 1\}$ (`rel_apart_{a}_{b}`), equal to $1$ iff $a$ and $b$ sit at *different* tables:
   $$\neg x_{a,t} \lor x_{b,t} \lor d_{a,b} \quad \forall t \in E(a) \cap E(b)$$
   $$\neg x_{b,t} \lor x_{a,t} \lor d_{a,b} \quad \forall t \in E(a) \cap E(b)$$
   $$x_{a,t} \Rightarrow d_{a,b} \;\; \forall t \in E(a) \setminus E(b), \qquad x_{b,t} \Rightarrow d_{a,b} \;\; \forall t \in E(b) \setminus E(a)$$
   Add $+W_{a,b} \cdot d_{a,b}$ to the minimised objective. (If $E(a) \cap E(b) = \emptyset$, add constant offset $+W_{a,b}$ with zero variables.)

2. **Negative Relationship ($W_{a,b} < 0$, $(a,b) \in E^-$)**:
   Introduce **one** Boolean co-seating variable $z_{a,b} \in \{0, 1\}$ (`rel_tog_{a}_{b}`), equal to $1$ iff $a$ and $b$ share a table:
   $$\neg x_{a,t} \lor \neg x_{b,t} \lor z_{a,b} \quad \forall t \in E(a) \cap E(b)$$
   Add $+|W_{a,b}| \cdot z_{a,b}$ to the minimised objective. (If $E(a) \cap E(b) = \emptyset$, zero variables and zero clauses are needed.)

3. **Strict Conflict (`strict_conflict`)**:
   Enforced as hard constraint `H4`:
   $$\neg x_{a,t} \lor \neg x_{b,t} \quad \forall t \in E(a) \cap E(b)$$

### Variable & Clause Complexity
- Extra Boolean variables: at most $|E^+ \cup E^-|$ (only 1 Boolean variable per active non-zero edge, independent of $|T|$!).
- Extra clauses: at most $2|T|\cdot |E^+| + |T|\cdot |E^-|$.
- Unrelated guest pairs generate **zero** variables and **zero** constraints.
