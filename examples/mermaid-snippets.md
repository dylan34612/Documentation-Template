# Mermaid snippets

Copy into `<div class="mermaid">…</div>` on HTML pages (or fenced `mermaid` blocks in Markdown designs).

Initialize once per page (handled by `assets/js/site.js` when Mermaid CDN is loaded):

```js
mermaid.initialize({
  startOnLoad: true,
  theme: "neutral",
  flowchart: { useMaxWidth: true, htmlLabels: true, curve: "basis" },
  sequence: { useMaxWidth: true }
});
```

---

## Flowchart LR — context

```mermaid
flowchart LR
  Sources[Source systems] --> Ingest[Ingestion]
  Ingest --> Raw[Raw / landing]
  Raw --> Curated[Curated domain]
  Curated --> Consumers[Apps / BI / APIs]
```

## Flowchart TD — decision

```mermaid
flowchart TD
  A[Source] --> B{Change volume?}
  B -->|Low| C[Snapshot]
  B -->|Medium| D[Watermark]
  B -->|High| E[CDC]
  C --> F[Validate]
  D --> F
  E --> F
```

## Flowchart TB — subgraphs / layers

```mermaid
flowchart TB
  subgraph Landing
    L1[Files / CDC / API]
  end
  subgraph Raw
    R1[1:1 raw]
  end
  subgraph Curated
    C1[Domain model]
  end
  L1 --> R1 --> C1
```

## Sequence — happy path + failure

```mermaid
sequenceDiagram
  autonumber
  participant Sched as Scheduler
  participant Src as SourceAdapter
  participant Curated
  participant Cons as Consumer

  Sched->>Src: Run(contract)
  Src->>Curated: Publish()
  Cons->>Curated: Query()
  alt Validation fail
    Curated-->>Sched: Alert + skip promote
  end
```

## Class — responsibilities

```mermaid
classDiagram
  class ContractRegistry {
    +LoadEnabledContracts()
  }
  class SourceAdapter {
    +ReadChanges(spec, cp)
  }
  class Publisher {
    +PublishCurated(rows)
  }
  ContractRegistry --> SourceAdapter
  SourceAdapter --> Publisher
```

## ER — relationships

```mermaid
erDiagram
  CUSTOMER ||--o{ ORDER : places
  ORDER ||--|{ ORDER_LINE : contains
  PRODUCT ||--o{ ORDER_LINE : "referenced by"
```

## State — lifecycle

```mermaid
stateDiagram-v2
  [*] --> Proposed
  Proposed --> Accepted
  Accepted --> Live
  Live --> Retired
  Retired --> [*]
```

## Gantt — coarse timeline

```mermaid
gantt
  title Domain delivery
  dateFormat YYYY-MM-DD
  section Build
  Landing path :a1, 2026-02-01, 28d
  Curated model :a2, after a1, 21d
```

## Styled flowchart (legend classes)

```mermaid
flowchart LR
  P[Transform]:::process --> D{OK?}:::decision
  D -->|yes| S[Publish]:::success
  D -->|no| E[Hold]:::error
  classDef process fill:#e2e8f0,stroke:#4a5568,color:#1a202c
  classDef success fill:#c6f6d5,stroke:#276749,color:#22543d
  classDef decision fill:#fefcbf,stroke:#975a16,color:#744210
  classDef error fill:#fed7d7,stroke:#c53030,color:#742a2a
```

---

## Tips

| Do | Don't |
|---|---|
| Stable ids (`SrcAdapter`) | Spaces in node ids |
| One idea per diagram | Mega-diagrams that need zoom to read |
| `autonumber` on sequences operators run | Invent systems not in discovery notes |
| Failure `alt` / red path when ops matter | Only happy-path for production runbooks |
| Link deep diagrams from section hubs | Drop orphan `.mmd` files with no HTML host |
