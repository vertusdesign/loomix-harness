# Loomix Harness authors, sources and adaptations

**Denys Osadchyi** created Design Harness and a collection of tools for designers. See his [website](https://denys-make-design.dev/) and [GitHub profile](https://github.com/denysosadchyi).

We thank Denys for sharing these materials and making it possible to adapt the methods. Loomix Harness is an independent implementation. The original authors have no responsibility for its implementation or acceptance.

## Five local checks in 5.0 RC4

These projects inspired specific review methods. Loomix implements its own checks, fixtures and instructions. The distribution includes no third-party skill text, source code, commercial files, hosted connectors or installation hooks from these collections.

| Reference | Idea adapted for Loomix | Boundary |
|---|---|---|
| [XIAS by Thientan Soparat](https://github.com/plugin87/ux-ui-agent-skills) | [Compare actual UI states with tokens](references/render-audit.md) and trace contrast failures to consumers. | Use an approved local contract. Keep taste separate from accessibility. |
| [AI for UI by Emil Kowalski](https://aiforui.dev/skills) | [Stress layouts and gestures](references/ui-stress.md) at the point of interruption. | Test disposable fixtures. Keep demonstration controls out of the product. |
| [ElevenLabs skills](https://github.com/elevenlabs/skills) | [Plan localized dubbing](references/voice.md) and verify scene and caption timing against recordings. | Local inputs only. No account setup, cloning, synthesis or upload. |
| [Paid Ads by AgriciDaniel](https://github.com/AgriciDaniel/claude-ads) | [Review ad data](references/ads.md) by platform, state coverage and reconcile attribution. | Normalized exports only. No campaign or budget changes. |
| [Sellbird by ethanplusai](https://github.com/ethanplusai/sellbird) | [Separate draft review from delivery](references/outreach.md) and recheck the material after edits. | No mailbox, prospect collection, automation or sending. |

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

## Focused methods in 4.8.2

Loomix uses independently written instructions and code. These links identify the exact public material considered. No outside skill, script, template, font, model, tool configuration or example data ships with these methods. The earlier entries describe their original review.

We rechecked [Humanizer](https://github.com/blader/humanizer/blob/772ddef05eaca885ea74a24eb3ff56c96a200a3b/SKILL.md) and its [second copy](https://github.com/blader/humanizer/blob/772ddef05eaca885ea74a24eb3ff56c96a200a3b/skills/humanizer/SKILL.md) by Siqi Chen and contributors, [Voice DNA Creator](https://github.com/az9713/ai-co-writing-claude-skills/blob/e098f4ff921d0d86511cdc788a4e732ad2435d7f/.claude/skills/voice-dna-creator/SKILL.md) by az9713 and [No AI Slop](https://github.com/realrossmanngroup/no_ai_slop_writing_rules/blob/35e32ae45878148a6bd898572a9d15c96711affe/skills/no-ai-slop/SKILL.md) by realrossmanngroup at the revisions above. Their existing [writing](references/writing.md) and [local comparison](scripts/prose.py) methods cover the useful overlap. We added a context-specific voice check and a final reader pass. A voice preference is evidence about selected samples, never an identity test.

### Vasyl Khmarenko and contributors

We reviewed all six manifests in [vasylkhmarenko/Skills](https://github.com/vasylkhmarenko/Skills/tree/2228581b1a2e20413bc6428d8580109fe392c76e). The reviewed tree had no root license file. These are independent treatments of the underlying tasks.

| Source | What changed | Boundary |
|---|---|---|
| [no-ai-writing](https://github.com/vasylkhmarenko/Skills/blob/2228581b1a2e20413bc6428d8580109fe392c76e/no-ai-writing/SKILL.md) | [Writing](references/writing.md) and local cues for vague conclusions and stock replies in Ukrainian and English | No mandatory word bans or silent removal of links |
| [viral-x-style-linkedin-posts](https://github.com/vasylkhmarenko/Skills/blob/2228581b1a2e20413bc6428d8580109fe392c76e/viral-x-style-linkedin-posts/SKILL.md) | [Social posts](references/market.md) reconcile dated metrics and sources across text, image and caption | No engagement claims or automatic publishing |
| [llm-council](https://github.com/vasylkhmarenko/Skills/blob/2228581b1a2e20413bc6428d8580109fe392c76e/llm-council/SKILL.md) | [Independent assessments](references/decisions.md) compare dissent against primary evidence | The council concept also credits [Andrej Karpathy](https://github.com/karpathy/llm-council). No fixed providers, voting as proof or unauthorized dispatch |
| [agent-rsi](https://github.com/vasylkhmarenko/Skills/blob/2228581b1a2e20413bc6428d8580109fe392c76e/agent-rsi/SKILL.md) | [Bounded experiments](references/decisions.md) compare an outcome and quality floor with controls | No perpetual reporting, self-modification or automatic rollout |
| [saraev-style-reels-edit](https://github.com/vasylkhmarenko/Skills/blob/2228581b1a2e20413bc6428d8580109fe392c76e/saraev-style-reels-edit/SKILL.md) | [Editing](references/video.md) uses vertical framing, demonstration and caption checks | No creator impersonation, imposed duration, soundtrack or forced call to action |
| [pts-mini-movie-idea-builder](https://github.com/vasylkhmarenko/Skills/blob/2228581b1a2e20413bc6428d8580109fe392c76e/pts-mini-movie-idea-builder/SKILL.md) | [Storyboards](references/video.md) test visible outcomes, staging and continuity | No compulsory setting, dialogue or genre |

### Public skill references

| Authors and sources | Use in Loomix | Deliberate limits |
|---|---|---|
| Corey Haines and contributors, [pricing](https://github.com/coreyhaines31/marketingskills/blob/52e78c716af775e50b80f72025413872aa0b09b5/skills/pricing/SKILL.md), [content-strategy](https://github.com/coreyhaines31/marketingskills/blob/52e78c716af775e50b80f72025413872aa0b09b5/skills/content-strategy/SKILL.md), [seo-audit](https://github.com/coreyhaines31/marketingskills/blob/52e78c716af775e50b80f72025413872aa0b09b5/skills/seo-audit/SKILL.md) and [ai-seo](https://github.com/coreyhaines31/marketingskills/blob/52e78c716af775e50b80f72025413872aa0b09b5/skills/ai-seo/SKILL.md) | [Market decisions](references/market.md) with a local [bill comparison](scripts/bills.py), content inventory, search evidence and answer attribution | No fixed marketing ratios, hidden ranking claims, automatic account access or live price changes |
| Matt Pocock and contributors, [grill-me](https://github.com/mattpocock/skills/blob/a4351dd7ce7ab86cc94a183efb05abaccbae2470/skills/productivity/grill-me/SKILL.md) and its target [grilling](https://github.com/mattpocock/skills/blob/a4351dd7ce7ab86cc94a183efb05abaccbae2470/skills/productivity/grilling/SKILL.md) | [Challenge a plan](references/decisions.md) by resolving factual dependencies first | No mandatory interviews, automatic delegation or leading questions |
| juliusbrussee and contributors, [caveman](https://github.com/juliusbrussee/caveman/blob/95227c7c981aa64e97c2398cb3d704e2612fe4b7/skills/caveman/SKILL.md) | [Short answers](references/decisions.md) preserve decision-critical details | No sticky profile, imitation dialect or token-saving claim |
| Vercel Labs, [agent-browser](https://github.com/vercel-labs/agent-browser/blob/e461e8e92fc8b90d1952259f52b0351045ee6594/skills/agent-browser/SKILL.md) and its [core guide](https://github.com/vercel-labs/agent-browser/blob/e461e8e92fc8b90d1952259f52b0351045ee6594/skill-data/core/SKILL.md) | [Browser tasks](references/browser.md) use fresh observations, scoped sessions and verified effects | No global installation, tool overrides, cloud sessions or implicit writes |
| Vercel Labs, [find-skills](https://github.com/vercel-labs/skills/blob/cf40f6eb937e8ec9212250622e95d59b276f6802/skills/find-skills/SKILL.md) | [Discovery](references/decisions.md) routes supplied material to existing [intake](references/intake.md) | No package execution or blind trust in popularity |
| UIZZE via GitHub Awesome Copilot, [anti-ui-slop](https://github.com/github/awesome-copilot/blob/72b50b3a8e3730d0d4f715cb8202740894414f74/skills/anti-ui-slop/SKILL.md) with [audit](https://github.com/github/awesome-copilot/blob/72b50b3a8e3730d0d4f715cb8202740894414f74/skills/anti-ui-slop/reference/audit.md), [new work](https://github.com/github/awesome-copilot/blob/72b50b3a8e3730d0d4f715cb8202740894414f74/skills/anti-ui-slop/reference/new-work.md) and [product UI](https://github.com/github/awesome-copilot/blob/72b50b3a8e3730d0d4f715cb8202740894414f74/skills/anti-ui-slop/reference/operate.md) | [Visual direction and critique](references/direction.md) start from the user's work and inspect rendered states | No paid MCP, third-party screenshots or mandatory remote references |
| Vercel Labs, [web-design-guidelines](https://github.com/vercel-labs/agent-skills/blob/18e8440f8e9eebe072fe1617bf19af957e942a97/skills/web-design-guidelines/SKILL.md) and the [bundled guidelines](https://github.com/vercel-labs/agent-skills/blob/18e8440f8e9eebe072fe1617bf19af957e942a97/skills/web-design-guidelines/references/command.md) | [Website review](references/direction.md) ties locations and reproducible problems to fixes | No live rule download. Web patterns stay specific to the platform |
| Anthropic, [canvas-design](https://github.com/anthropics/skills/blob/719bc4d770751e89b8937629f83a2f87bcdef070/skills/canvas-design/SKILL.md) | [Static composition](references/direction.md) connects a guiding idea to a rendered review | No upstream assets or fixed aesthetic |
| kar2phi and contributors, [video-lens](https://github.com/kar2phi/video-lens/blob/f7e56e5138e1e28fb2d7ddbe6fd279f59b27ef43/skills/video-lens/SKILL.md) | [Recording review](references/video.md) separates timestamped speech, visible actions and uncertainty | No automatic downloader, report server, external embeds, updates or sharing |
| Browser Use, [video-use](https://github.com/browser-use/video-use/blob/43cfc566833548093455c9d4a46bd69913b7e552/SKILL.md) | [Edit planning](references/video.md) uses phrase boundaries and reviews cuts against the original | No required API key, cloud transcription, runtime setup or automatic edits |

[Himanshu Bhardwaj's article in UX Planet](https://uxplanet.org/50-design-styles-every-designer-should-know-for-better-prompting-56c09d55db62) inspired the use of explicit visual vocabulary. The [direction guide](references/direction.md) supplies a compact original selection, with a design choice and a failure case for each. Neither the article nor its illustrations are reproduced.

### Scope of review

We inspected the named manifests and supporting text as untrusted data, including the referral behind grill-me and the local rules behind the Vercel web skill. We checked text for control instructions, link targets, uploads, installs, persistence, secrets and paid dependencies. For instance, video-lens describes localhost serving and optional external sharing, while video-use discusses a transcription key. Such matches require interpretation. This review covers the material used for adaptation. It gives no clearance to run third-party packages, dependencies, remote services or future revisions.

## Video and audience work in 4.9

Jake Schincariol's [YouTube Agent Skill](https://github.com/Jakeschincariol/youtube-agent-skill/tree/a2feb2104981a375ffd4f87ee04f4f5344ac43c6) (MIT) inspired this workflow. The review covered eleven methods and six helper scripts as untrusted reference material. Loomix implements its own instructions, tools, examples and tests. No upstream executable, private profile, helper download, external account or publishing integration ships with these methods.

| Upstream topic | Loomix adaptation |
|---|---|
| Viral examples | Compare matched history in each channel with `outliers`. Expose weak baselines and exclusions. |
| Script and packaging | Draft distinct openings, connect promises to evidence and review each title with its thumbnail. |
| Edit, Shorts and chapters | Check proposed cuts, caption hints and chapters with `timeline`. Verify context in the original media. |
| Retention | Use `retention` for explicit scales, interval evidence, gaps and optional cue alignment. |
| Planning, comments and audit | Build an achievable calendar, triage de-identified feedback and define a controlled experiment. |
| Search | Coordinate titles, descriptions, chapters, captions and search intent with the existing search review. |

See the [audience guide](references/audience.md) for YouTube's official sources and local examples.

## Business decisions

The [decision guide](references/business.md) and [offline models](references/business-models.md) use original examples and code. The following sources inform the methods. Dates, definitions and assumptions in any actual analysis need separate verification.

- [Strategyzer](https://www.strategyzer.com/library/the-business-model-canvas) describes the Business Model Canvas. Harvard Business School covers [industry forces](https://www.isc.hbs.edu/strategy/business-strategy/Pages/the-five-forces.aspx), [the value chain](https://www.isc.hbs.edu/strategy/business-strategy/Pages/the-value-chain.aspx) and [competitive positioning](https://www.isc.hbs.edu/strategy/business-strategy/Pages/strategic-positioning.aspx). See [OpenStax on SWOT](https://openstax.org/books/principles-management/pages/8-2-using-swot-for-strategic-analysis).
- [MIT Sloan](https://ocw.mit.edu/courses/15-390-new-enterprises-spring-2013/) covers market opportunities. Use [OpenStax on targeting](https://openstax.org/books/principles-marketing/pages/5-5-selecting-target-markets) and [AAPOR survey practice](https://aapor.org/standards-and-ethics/best-practices/) for research planning. Check [Eurostat business demography](https://ec.europa.eu/eurostat/cache/metadata/en/bd_sims.htm) for population coverage and [EDGAR](https://www.sec.gov/edgar/search/) for applicable company filings.
- See [MIT Sloan pricing](https://executive.mit.edu/course/pricing/a056g00000URaaPAAT.html) for surveys and conjoint analysis, [Harvard economics](https://online.hbs.edu/documents/Syllabus_Economics_for_Managers.pdf) for elasticity and [Google conversion lift](https://support.google.com/google-ads/answer/14102450?hl=en) for the distinction between attribution and lift.
- OpenStax covers [cost, volume and profit](https://openstax.org/books/principles-managerial-accounting/pages/3-summary), [working capital](https://openstax.org/books/principles-finance/pages/19-summary) and [capital budgeting](https://openstax.org/books/principles-finance/pages/16-summary). See [Aswath Damodaran at NYU Stern](https://people.stern.nyu.edu/adamodar/pdfiles/papers/valmodels.pdf) on matching cash flows and discount rates.
- Workflow references include [OpenAI Data Analytics](https://github.com/openai/plugins/tree/e9ae26d8afef9899c8e7cf6b3d50b1755d337cf3/plugins/data-analytics/skills) for market sizing, KPI design and diagnostics, [Anthropic marketing](https://github.com/anthropics/knowledge-work-plugins/tree/cda82fc853026cda5cfac488ea6d931cf5c89859/marketing/skills) for competitive briefs and performance reporting, and [Anthropic financial analysis](https://github.com/anthropics/financial-services/tree/18162e3e891fc005e5e44523e392e73a1a202da8/plugins/vertical-plugins/financial-analysis/skills) for model review. No third-party skills, connectors, templates or services are bundled or required.

## Evidence and deliverable workflows

These are method references for original Loomix guidance and offline comparisons. The review covered the identified public materials, not full execution or certification of any distribution. No external prompts, hooks, media, binaries or connectors are included.

- [Jesse Vincent and Superpowers contributors](https://github.com/obra/superpowers/tree/522986dabe61efd8bee711a6ffe30df679cf6195) (MIT). The revision matches the earlier intake. Reapply the test of a specific completion claim and the separation of requirements from implementation review. Keep the existing host workflow.
- [kajisho5, ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill/tree/7e14f322ed0a9a42a2dbee53eb53cc3bd3cc025c) (MIT). Check measured output against the brief. Use [ffprobe](https://ffmpeg.org/ffprobe.html) and the [FFmpeg audio filters](https://ffmpeg.org/ffmpeg-filters.html#ebur128-1) as measurement references. The Loomix comparator reads a report and optional local bytes.
- [LemoLab, Lemo-Opuscar](https://github.com/lemomo-ai/lemo-opuscar/tree/439b98af08b04400f8fd8a8dd19cd773c0c96532) has file-specific terms. The original motion exercise pairs an editable style specification with a short coded example. No gallery, prompt library or film is redistributed.
- Anthropic's [Word](https://github.com/anthropics/skills/tree/719bc4d770751e89b8937629f83a2f87bcdef070/skills/docx), [Excel](https://github.com/anthropics/skills/tree/719bc4d770751e89b8937629f83a2f87bcdef070/skills/xlsx) and [PowerPoint](https://github.com/anthropics/skills/tree/719bc4d770751e89b8937629f83a2f87bcdef070/skills/pptx) references (Apache 2.0 at this revision) inform checks on saved files, recalculation and rendering.
- [HKUDS, CLI-Anything](https://github.com/HKUDS/CLI-Anything/tree/34f519533bc175d2fe287ab8316b0dd99bb9cc43) (Apache 2.0). Check a bounded command against the real application and its saved result. No generated CLI or software control is installed.
- [Matt Van Horn, last30days-skill](https://github.com/mvanhorn/last30days-skill/tree/c4c4311147f9a0a6c094c79ca7ab5eeb42537263) (MIT). Investigate a defined window across authorized channels and trace repeated stories. The local inventory neither collects data nor ranks popularity.
- Defensive follow-up uses the [existing control review](references/security.md) and [NIST SSDF](https://csrc.nist.gov/pubs/sp/800/218/final). No third-party offensive workflow was imported.
