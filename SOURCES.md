# Loomix Harness authors, sources and adaptations

**Denys Osadchyi** created Design Harness and a collection of tools for designers. See his [website](https://denys-make-design.dev/) and [GitHub profile](https://github.com/denysosadchyi).

We thank Denys for sharing these materials and making it possible to adapt the methods. Loomix Harness is an independent implementation. The original authors have no responsibility for its implementation or acceptance.

## Design Harness

We reviewed the [workshop materials](https://drive.google.com/drive/folders/1ViX82xJyFKeyyjLb0qsuq5MAvS_6hArw), [full template](https://drive.google.com/drive/folders/1XJD0ArWKt53XjCZytcnuSCUO01T7WH99), [workflow rules](https://drive.google.com/file/d/1eJIxtZ2Q_G0lU0itHgT6ux06u3gE7Pl4/view) and [state map](https://drive.google.com/file/d/1lsq2hKkw4nufRv1VjnUIthd74VEY2TSy/view). The adaptation follows the eight steps of the full method. It excludes the earlier, shorter template-building program.

- We adopted MICRO, FAST and FULL, a shared baseline of facts, stable requirement IDs, independent plans, technical review, separate write scopes, acceptance, revisiting stale decisions and cross-project handoff. We implemented the E1, W1, W2 and I1 checkpoints and the TWO_PASS approach.
- [Loom](scripts/flow.py) ties local commands, records and checks to the implementation fingerprint. Scope complements risk level. A failure sends the task back for correction without a fixed retry limit or automatic approval. Loom separates implementers, planners, the technical adviser and final reviewers more strictly.
- The environment determines which participants and providers are available. Loom assigns no fictional model identities to Fable, Astra or SOL. A single provider requires separate clean contexts. Records alone cannot prove independence. The owner retains product decisions.

## Tools

Links point to the reviewed revisions of [Denys Osadchyi's](https://github.com/denysosadchyi) repositories. Public contribution histories for Figmosha, UX Auditor and web-starter also list [theslowcolours-cell](https://github.com/theslowcolours-cell). Some Yamleer commits credit den. We make no assumptions about whether these accounts represent the same person.

| Source | Method or format | Loom implementation and limits |
|---|---|---|
| [Design Spec Framework](https://github.com/denysosadchyi/design-spec-framework/tree/91869c83d0a07789a26d5fdd8eafea37ef49a91a) | Planning from brief to handoff and phase outputs | [Phases and table checks](scripts/bridges.py). Reopened phases require a fresh assessment. Loom runs no embedded commands and creates no Git tags automatically |
| [UX Auditor](https://github.com/denysosadchyi/ux-auditor/tree/077b96517ffba707e750c0a88c3d8bf2f5ef687b) | Reproducible scenario, on-screen evidence and DOM geometry | [Browser observations](scripts/probe.js), keyboard, focus, obstructions and exits. No conversion assumptions or automatic publishing |
| [web-starter](https://github.com/denysosadchyi/web-starter/tree/705081b36c4522fadd0099085e5606596792a329) | Component reuse, tokens and responsiveness | [Narrow and wide screen checks](scripts/design.py) with separate rules for native UI. Page styles stay local |
| [Yamleer](https://github.com/denysosadchyi/yamleer/tree/36c0ff289db0992ba3d5607d97464804254d86f7) | Declarative screens, slots, blocks and primitives | [Vocabulary and relationship checks](scripts/yamleer.py) and a local screen index. The full original renderer is outside the package |
| [Comments Harness](https://github.com/denysosadchyi/comments-harness/tree/a1c66089e56c0f2630a313ed0d293bc891893cb5) | Note format, coordinates and resolution states | [Array import](scripts/bridges.py) checks requirements and detects omissions. No automatic code changes, servers or third-party html2canvas-pro module |
| [Figmosha](https://github.com/denysosadchyi/figmosha2/tree/1fe47e0531decb0faceefd6ba24b354ceb0c8ef0) | Figma target list and read result format | [Export checks](references/bridges.md) match the exact key and nodes. The bridge, console operations and document editing remain external |
| [Design Token Generator](https://github.com/denysosadchyi/design-token-generator/tree/cb615014312fac996642dc91feb557e5b84d09cb) | CSS and JSON color formats, transparency and contrast | [Palette checks](scripts/tokens.py) use actual pairs and roles. The designer chooses brand colors |
| [fit4me-tokens](https://github.com/denysosadchyi/fit4me-tokens/tree/7bb7a961d968bd2c0b09642284e254ee53accac3) | Practical example of multiple themes | We checked name parity across light and dark palettes. The package contains only original synthetic examples |
| [Styles → Token Migration](https://github.com/denysosadchyi/styles-to-token-migration/tree/610ecaf9d0f18eef3f19b890325a6e21d0c2e1d3) | Fill, stroke and state roles and semantic variables | [Planning and re-export](references/tokens.md) check completeness and reject ambiguous mappings. Loom makes no automatic Figma writes |

We selected reusable methods and formats from 23 public repositories. Portfolios, course examples, product experiments, forks and domain-specific automations remain outside the shared dependencies. Loom implements the methods and exchange contracts independently. Its components load no code from these sources. The package excludes the authors' original programs, slides, template text, application palettes and assets.

## Base version and dependencies

We retained the [Loom-foo credits](ATTRIBUTION.md), including Viktor Cherniavskyi, ejct and earlier contributors, and the [existing license](LICENSE). Loom Lite 3.0 added workflow execution, local validation, compatibility checks, examples and the interactive report. Install optional [PyYAML](https://github.com/yaml/pyyaml) and [Playwright](https://github.com/microsoft/playwright-python) tools separately.

## Sources for 3.2

Loomix Harness independently implements selected principles and checks. The package excludes third-party skills, launch scripts, prompts, author profiles, fonts and design samples. [Attribution](ATTRIBUTION.md) preserves earlier credits and license notices.

We reviewed sources in the order below. Website reviews used public pages without signing in or submitting domains. Seven ZIP files contained 3,084 file entries, including 153 SKILL.md files with test variants and mirrors. We inspected text, links, permission descriptions and supporting files statically. We examined the context of signals for data transfer, instruction priority, hidden actions and suspicious addresses. We ran no third-party commands. The findings apply only to the listed revisions.

The [register of manifests, revisions, fingerprints and signals](https://github.com/vertusdesign/loomix-harness/blob/v3.2.0/audits/skills-3.2.md) is also in the clone and ZIP at `audits/skills-3.2.md`. We made no safety determination for 59 binary entries and two ZIP links. We also inspected the files of Anthropic's nested component archive in memory. A clean scan cannot exclude deliberate obfuscation, changed remote content or behavior of downloaded dependencies.

### 1. Zaites

[Zaites](https://zaites.com/) showcases pages, interactions and motion. The [public MCP description](https://zaites.com/mcp) covers retrieving material through an account. In light of the [terms of use](https://zaites.com/terms), we excluded the catalog, templates and prompts. [Loom Design](references/product-design.md) explains how to justify a pattern, map it to a local component and check interruption, keyboard use and reduced motion. Each scenario keeps a single decision record.

### 2. SagBot

[SagBot](https://sagbot.app/) analyzes site visibility in search and answer systems. Its bookmarklet sends the address to the service. The [MCP description](https://sagbot.app/mcp) explains when results are public. [presence](references/presence.md) reads only local files supplied individually. It examines headings, answer text, internal links, canonical URLs, JSON-LD, robots rules and sitemaps. It makes no citation forecasts. Owners may intentionally restrict indexing.

### 3. Cloudflare

[Security Audit Skill](https://github.com/cloudflare/security-audit-skill/tree/ff8913ca900023b4b50b7d0db54fb9c321d7d29f) by Cloudflare, Inc. MIT. Two manifests. We extended [engineering review](references/engineering.md) with trust boundaries, evidence sources, separate assessments of impact and confidence, and checks for alternative explanations. `scan-deps.cjs` can send package data to OSV and registries. `run-agents.cjs` delegates work. Lookalike registry domains appear in tests. We excluded external requests and agent launches.

### 4. Jesse Vincent and Superpowers contributors

[Superpowers](https://github.com/obra/superpowers/tree/522986dabe61efd8bee711a6ffe30df679cf6195). MIT. 15 manifests. `hooks/session-start` adds instructions automatically. Additional scripts include a local server, dependency installation and GitHub operations. We retained the Design Harness workflow and role separation. We clarified how to establish why a test fails, capture a case before a fix and stress-test instructions. Session startup, local rule priority and permissions stay unchanged.

### 5. Anthropic

[Skills](https://github.com/anthropics/skills/tree/719bc4d770751e89b8937629f83a2f87bcdef070) by Anthropic and contributors. 20 manifests including the template. Check terms for each item. Examples include API access, file transfers, CLI calls, shell execution in `with_server.py` and dependency downloads. Our [method selection exercises](references/benchmark.md) require none of these mechanisms. We adapted positive examples, closely matched negative cases and independent reading without explanations from the author.

### 6. Trail of Bits

[Skills](https://github.com/trailofbits/skills/tree/c8b882174a4a67ef0ff56ea9eb1f02fd62e764e5) by Trail of Bits and contributors. CC BY-SA 4.0. 100 manifests. `gh-cli` intercepts commands, `modern-python` replaces entry points, `fp-check` runs external tools and `second-opinion` can send changes to another model provider. We imported no plugins, rules or ready-made checkers. For our own code, we expanded comparisons between requirements and observed effects, tracking of unreviewed areas, searches for related regressions and independent acceptance after fixes.

### 7. Rossmann Group

[No AI Slop Writing Rules](https://github.com/realrossmanngroup/no_ai_slop_writing_rules/tree/35e32ae45878148a6bd898572a9d15c96711affe) by realrossmanngroup covers Louis Rossmann's style. Four manifests, including two mirrors. The revision lacks a root license file. The instructions prescribe a specific voice and absolute prohibitions. Our [editing guide](references/writing.md) checks what happened, how and on what evidence. Punctuation and a particular person's voice cannot establish authorship.

### 8. az9713

We reviewed [Voice DNA Creator on skills.sh](https://www.skills.sh/az9713/ai-co-writing-claude-skills/voice-dna-creator) and all 11 manifests in the [original repository](https://github.com/az9713/ai-co-writing-claude-skills/tree/e098f4ff921d0d86511cdc788a4e732ad2435d7f). The revision lacks a root license file. The manifest calls for writing a profile to a file. The documentation separately recommends an online JSON validator. We found no evidence that the reference triggered automatic profile submission. [prose](references/writing.md) derives numeric ranges from explicitly supplied samples, excluding the holdout. It neither persists the profile nor submits content to online forms or email.

### 9. Siqi Chen

[Humanizer](https://github.com/blader/humanizer/tree/772ddef05eaca885ea74a24eb3ff56c96a200a3b) by Siqi Chen and contributors. MIT. One manifest. A defensive warning about commands embedded in text triggered the instruction interference signal. Separate package installation and verification commands exist. We adopted checks for relevance to the reader, boundaries between instructions and samples, and rereading to catch lost meaning. The tool estimates no probability of machine authorship. Editorial signals never change text automatically.
