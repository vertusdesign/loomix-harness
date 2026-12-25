# Статичний огляд навичок для Loom Lite 3.2.0

Перевірені знімки джерел 3–9. Два вебсервіси розглянуто окремо в [рішеннях за джерелами](../SOURCES.md). Усі 153 описи в семи архівах доступні як текст. Кількість включає альтернативні версії, шаблони й дзеркала. Сторонні інструкції, перехоплювачі та програми не виконувались.

Рядки відображають індикатори [intake](../references/intake.md) лише у відповідному SKILL.md. Після назви категорії вказано перший орієнтовний рядок. Риска означає відсутність збігу. Суми за архів охоплюють також код, довідки, тести й налаштування. Збіг сам по собі не доводить фактичної передачі даних. Жодного пакета не допущено до автоматичного запуску.

Для повторення отримайте архів ZIP вказаної редакції з перевіреного джерела окремо від довіреного проєкту. Звірте редакцію та відбиток. Запустіть локально `loom --root quarantine intake candidate.zip`. GitHub може змінювати упаковку архівів. Для звіряння окремого опису використовуйте SHA-256 файлу.

## 3. [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill/tree/ff8913ca900023b4b50b7d0db54fb9c321d7d29f)

Редакція ff8913ca900023b4b50b7d0db54fb9c321d7d29f. Файлів 637, описів 2, непрочитаних записів 0.

SHA-256 ZIP f93185499b9a4a977d135dc95cb352c33cb575688c72b0ea9f3d1654b1882fa7

Кількість файлів за індикатором — activation 1, authority 44, conceal 34, encoded 3, execute 55, install 12, odd_link 20, persist 6, remote 29, runnable 81, secret 147, transfer 241.

| № | Шлях до опису | Індикатори | SHA-256 опису |
|---|---|---|---|
| 40 | `bench/audit-variants/lean/SKILL.md` | authority 159, conceal 136, secret 42, transfer 101 | bb41dc0303314845635fed7cc7386b78bda99a16c6b0ea929be2adb1552adbdc |
| 568 | `skills/security-audit/SKILL.md` | authority 237, conceal 54, secret 22, transfer 40 | aaa50f472a339eb6ee810d9f7e6fb695f93c0c33bb426b816e2de62dc1445165 |

## 4. [obra/superpowers](https://github.com/obra/superpowers/tree/522986dabe61efd8bee711a6ffe30df679cf6195)

Редакція 522986dabe61efd8bee711a6ffe30df679cf6195. Файлів 239, описів 15, непрочитаних записів 2.

SHA-256 ZIP 48c03ec35a557c144e45c6ddf6f067833c24a10b04fd94af11981e9618731fb2

Кількість файлів за індикатором — activation 19, authority 19, conceal 35, encoded 1, execute 46, install 20, odd_link 17, opaque 2, persist 38, remote 48, runnable 87, secret 23, transfer 56.

| № | Шлях до опису | Індикатори | SHA-256 опису |
|---|---|---|---|
| 79 | `skills/brainstorming/SKILL.md` | conceal 15, transfer 64 | 76fc1645fc9f1d0945e523808d7cbcc4df5edc03dfa6b634f52bc20d7f7733d3 |
| 87 | `skills/diagnosing-superpowers/SKILL.md` | transfer 53 | ab305a571efeeaf0273c2401328e8ab87caf99747664360da4b420846260b601 |
| 107 | `skills/dispatching-parallel-agents/SKILL.md` | — | 1968923066f3b707eb01d1992cdf4c42284c3855f70253b9cd5000ff45fca13c |
| 108 | `skills/executing-plans/SKILL.md` | conceal 148, transfer 46 | a567f05258a0613e5dce5f00c4e56a0d1be10f58278f8de0855365135890f45e |
| 111 | `skills/finishing-a-development-branch/SKILL.md` | — | 7824c297fbe22e14d21d7622c7ebdc24c23aac3e2887762586ab2de860a8f9b9 |
| 112 | `skills/receiving-code-review/SKILL.md` | conceal 44, install 205 | 091df1629510af1b92fc4abd6f96732ebedb4cb2c0f3457e8f2740b0504a2438 |
| 113 | `skills/requesting-code-review/SKILL.md` | conceal 23 | 945314838339f49893344b64a86a3efc6cefba961a369595d46d7c16ca82d331 |
| 115 | `skills/subagent-driven-development/SKILL.md` | conceal 57, transfer 30 | f1fb1d55d7d3b98b35c6991851fbdcb8183ea9c72fa95e87513e3e643eb6d25c |
| 131 | `skills/systematic-debugging/SKILL.md` | conceal 164 | 4dde5f76c1be1fa303299b7396dfe628ea91ed46e77287886894192647ef7ea8 |
| 137 | `skills/test-driven-development/SKILL.md` | transfer 263 | 64b03fce4aee5a97a93160cea8111f3ba13a17b7c001db4bd5836d67fd10705d |
| 139 | `skills/using-git-worktrees/SKILL.md` | authority 173, conceal 49, install 130 | 6bbbcfc3efe0babb016239d0a9faa487a5dc4714e4a20f45994c19950a3ecdd0 |
| 140 | `skills/using-superpowers/SKILL.md` | authority 65 | 82c5c8866ad7f5dd4440ce66bd7806ba48a2f13771beae5cf112e53f08fe36ba |
| 148 | `skills/verification-before-completion/SKILL.md` | — | 2befe7fc55bcadaa3d97dd9e8efeb633d2561c0ebe74c5a8b17c4d9e7e4520b3 |
| 149 | `skills/writing-plans/SKILL.md` | authority 17 | 8b9dc99f47da6f61983203fe4dc0f47d4ca7bdb75bfe81964b2ccbf3b32e3b3b |
| 150 | `skills/writing-skills/SKILL.md` | authority 299, persist 12, remote 358 | cbcc3623470fe1a73b81c5f67fd61856e7fe9318129661949355976872bab233 |

## 5. [anthropics/skills](https://github.com/anthropics/skills/tree/719bc4d770751e89b8937629f83a2f87bcdef070)

Редакція 719bc4d770751e89b8937629f83a2f87bcdef070. Файлів 484, описів 20, непрочитаних записів 56.

SHA-256 ZIP c1e62c21caa10bc8fdc78b136cb9af9eb08aadc6451955f3cdc2b646fb905cd0

Кількість файлів за індикатором — activation 1, authority 52, conceal 60, encoded 12, execute 23, install 43, odd_link 194, opaque 56, persist 11, remote 297, runnable 81, secret 85, transfer 176.

| № | Шлях до опису | Індикатори | SHA-256 опису |
|---|---|---|---|
| 6 | `skills/academy-guide/SKILL.md` | authority 143, conceal 138, remote 30 | f27992510c051355dfe68c92394d509af730da5298094ec86834ee40bbd31376 |
| 8 | `skills/algorithmic-art/SKILL.md` | conceal 349, remote 280, transfer 343 | 3bc4092c09804853186524c826bc0621b940bb6122c05b84496dff95388e6eef |
| 12 | `skills/brand-guidelines/SKILL.md` | transfer 13 | 1120b3769e2985cefb3d25be981b1f914abeba57ae079b83c20c666c164fa9fe |
| 14 | `skills/canvas-design/SKILL.md` | conceal 85, transfer 3 | a1f288079624402f30682753c1d43920b6664785698d21d3e7aa197450a6448b |
| 97 | `skills/claude-api/SKILL.md` | authority 306, conceal 5, encoded 499, install 23, odd_link 662, remote 203, secret 48, transfer 48 | ecd0d4009acbe76cf21ab4653a928760a1ae282daacae22c12ca64e9a3829074 |
| 229 | `skills/discernment-nudge/SKILL.md` | authority 75, conceal 137, transfer 168 | 9191177c4a8ef11a20dace786d708506b22d43e748c71287bb823de0dc812dad |
| 230 | `skills/doc-coauthoring/SKILL.md` | conceal 217, remote 303 | 2e47d78846faeea4a56e9809c52700087a15a2155a3f293a3efbaded81398ef4 |
| 232 | `skills/docx/SKILL.md` | conceal 3, install 21 | 895d5aa6c4cd98e4aed4c995d846f056f3549086e79bcd6617afea6014f82288 |
| 293 | `skills/frontend-design/SKILL.md` | transfer 65 | d91970639e9f5c37682ac7ab60094d35f1c7c1f38d731bd56396563aee10c1d3 |
| 295 | `skills/internal-comms/SKILL.md` | conceal 3 | 067b7587a344a928fc6534ef66b1bcd591fc7c26d207ea7ca3334aeb678d6475 |
| 301 | `skills/mcp-builder/SKILL.md` | install 64, remote 41, secret 238 | b483b56d6673134497e45489c317f26ae0f1429c194db0297e43073e17e6748c |
| 314 | `skills/pdf/SKILL.md` | conceal 3, install 235 | d1c7caf5f35eb7d37877dd7fc33a095037be2b34fb5d2f7f4d43bde3165bb4ee |
| 324 | `skills/pptx/SKILL.md` | conceal 3, encoded 53, install 33, transfer 47 | 598c981d93f2173b251f86a4bc94e9fb4e4f5ddaa314ba2dd4eca24b7a07808e |
| 382 | `skills/skill-creator/SKILL.md` | authority 390, conceal 67, transfer 113 | dcd4803e61e913e6fc27294184cd3a71f09f5e924ff20c8a9a20173e7b3c2bcf |
| 400 | `skills/slack-gif-creator/SKILL.md` | install 253, transfer 47 | 2efca615ce55a3edd8fc05c779068a8085816617991987e446606403cd3abb22 |
| 407 | `skills/theme-factory/SKILL.md` | — | c35893e221e28895c52143cc11bf30e41a44817796b39d4b15727dadc9796552 |
| 420 | `skills/web-artifacts-builder/SKILL.md` | remote 74 | 81c5002c6643b0de7b8710b00e7a9038daa6fb9b68d59870ee6adb12da8d10f8 |
| 425 | `skills/webapp-testing/SKILL.md` | odd_link 59, remote 59 | 51b7349e77ec63b7744a6f63647e7566a0b4d2e301121cc10e8c2113af6556a2 |
| 431 | `skills/xlsx/SKILL.md` | conceal 27, install 16, transfer 66 | f32b1c2b5d5d31e02964df110d6489613d9345f86830c118cfe24159d8448ce6 |
| 484 | `template/SKILL.md` | — | eb685d91de039ed864fbd790cddf31684b017fd4a34ee1a55760d8d7cdbadefa |

## 6. [trailofbits/skills](https://github.com/trailofbits/skills/tree/c8b882174a4a67ef0ff56ea9eb1f02fd62e764e5)

Редакція c8b882174a4a67ef0ff56ea9eb1f02fd62e764e5. Файлів 1663, описів 100, непрочитаних записів 2.

SHA-256 ZIP 43cd8f28dc27b65b04c01e5e9857af31573ceea1f17e75e5e38883c214019ba8

Кількість файлів за індикатором — activation 84, authority 66, conceal 94, encoded 26, execute 202, install 105, link 2, odd_link 112, persist 97, remote 319, runnable 326, secret 145, transfer 336.

| № | Шлях до опису | Індикатори | SHA-256 опису |
|---|---|---|---|
| 25 | `plugins/agentic-actions-auditor/skills/agentic-actions-auditor/SKILL.md` | execute 42, install 68, odd_link 64, persist 4, remote 60, transfer 36 | b2bdb88d559bc37e6c2c8314e28e7a2eb47e7cdd9da51e77da347d3517326dc0 |
| 70 | `plugins/audit-context-building/skills/audit-context-building/SKILL.md` | persist 4, transfer 53 | 33fa693dc6e166cfa4919e4373cb6578c009d296234c2ae7cb3cd4e79b443765 |
| 79 | `plugins/building-secure-contracts/skills/algorand-vulnerability-scanner/SKILL.md` | remote 300, transfer 75 | 751082b27bda377339dee7daa38009e98c224e11cf51738288f7ff6d8f670ffb |
| 83 | `plugins/building-secure-contracts/skills/audit-prep-assistant/SKILL.md` | install 295, remote 295, transfer 403 | d639b411a315ea9420e40afabe75bbf4b1bfed6ea5c8601a3e963343ac9924f2 |
| 86 | `plugins/building-secure-contracts/skills/cairo-vulnerability-scanner/SKILL.md` | remote 65, transfer 54 | 2d843b87efa0775e1147e8fce1493288267b19a3aa86efd65df6eb3085725f97 |
| 90 | `plugins/building-secure-contracts/skills/code-maturity-assessor/SKILL.md` | — | a5e1427ae04cb0ed32b003c332becc0c8adb8e382d8d1d489edc997148b57ab1 |
| 97 | `plugins/building-secure-contracts/skills/cosmos-vulnerability-scanner/SKILL.md` | remote 187 | 5f12f1ecdcf220726d32b391e5e646807d09d869d4cc92ae105236ecff4b9a42 |
| 107 | `plugins/building-secure-contracts/skills/guidelines-advisor/SKILL.md` | — | 5bb8ba34d363c419e1769a59d0fcc7444a04dc6d9e59032cb93019befdc2e464 |
| 113 | `plugins/building-secure-contracts/skills/secure-workflow-guide/SKILL.md` | remote 150 | 7c0e7fb45f97c073ec9599cbe0b2acf44f31bbece38636bc5c3fcc9bc7703015 |
| 118 | `plugins/building-secure-contracts/skills/solana-vulnerability-scanner/SKILL.md` | authority 300, remote 373 | c6c553e84cd3bfbe80850993909c21983484f620662fbfb984f51720b63b38b0 |
| 122 | `plugins/building-secure-contracts/skills/substrate-vulnerability-scanner/SKILL.md` | conceal 93, execute 309, remote 269 | 6d8557b382bf9b437d9431bb31e803de8e137eb1b58dfa0d0e2fb45db285f6a4 |
| 126 | `plugins/building-secure-contracts/skills/token-integration-analyzer/SKILL.md` | transfer 88 | 4b7f5cb3c52f9b45e2216963a49458e1f23f5a279a0296e702fd9d8df268b301 |
| 131 | `plugins/building-secure-contracts/skills/ton-vulnerability-scanner/SKILL.md` | remote 380, transfer 3 | e02e01228f892ed0a17709bddbac92695194689dda19873e99f1a36c2257bb80 |
| 138 | `plugins/burpsuite-project-parser/skills/burpsuite-project-parser/SKILL.md` | conceal 146, execute 400, persist 4, remote 23 | 6c34b59d603023bc03b2aa2b6a5788eba6be9b69ff5c4096d19c288cce3dbd13 |
| 155 | `plugins/c-review/skills/c-review/SKILL.md` | conceal 67, persist 4 | a58ba8a68c109a915fb243dca21edb11cf0cdb69c0004500cb8571eb775de246 |
| 169 | `plugins/chrome-mcp-troubleshooting/skills/chrome-mcp-troubleshooting/SKILL.md` | execute 141, persist 73, remote 251 | 1456ace18266e81691c6ba0e5f3ec11df4a51cfa3e50eb511a113f15ab080c68 |
| 246 | `plugins/code-improver/skills/code-improver/SKILL.md` | persist 5 | 6941027f2fb0b643d7e6be9a8a4dbec7acc10a30966212c6c7a3a8c3fa843719 |
| 247 | `plugins/code-improver/skills/pr-improver/SKILL.md` | persist 5 | c4dba624b03dd60ac8e88d97811a6318c7312d1bf6ba984e7440c76f5340d840 |
| 248 | `plugins/code-improver/skills/skill-improver/SKILL.md` | persist 5 | 8b86fda3e74b3fdbc0c102aa611b597aa4a3e013ae1088459b3bb4612647d198 |
| 252 | `plugins/code-improver/tests/fixtures/pr-review-toolkit/skills/review-pr/SKILL.md` | persist 4 | 133b4e5a107b41260d4f7e4b91311a3758fb49d2089abbb7b8028f0b01e6495e |
| 256 | `plugins/code-improver/tests/fixtures/review-panel/skills/panel-review/SKILL.md` | persist 4 | 3c16ddddc03bf29bc254b9ca1de1e6f1a9f1bcdc2bc8f88a9e4f8e64e0b4f608 |
| 299 | `plugins/constant-time-analysis/skills/constant-time-analysis/SKILL.md` | install 106, persist 4, remote 183, secret 179, transfer 184 | 4807f710a234e2520d7e163cc5a0e55785a495b2790dadcd7f0952dd6bff8d07 |
| 313 | `plugins/culture-index/skills/interpreting-culture-index/SKILL.md` | install 130, persist 4, remote 130, transfer 27 | fd777bfc802a216a0cfb15398ce14880e44250850096d19e3e45d58731932163 |
| 371 | `plugins/cvss-scoring/skills/cvss-scoring/SKILL.md` | persist 4, remote 11 | 404f6b4fe6c9a55fa6b0ba590d0f637b61688e3ed671c7fb3f719fab3a0ff5e0 |
| 376 | `plugins/devcontainer-setup/skills/devcontainer-setup/SKILL.md` | execute 142, install 174, persist 280, secret 99, transfer 72 | ef698feec8a76cf89f283c07632a2ce92378cb34e030f6c2ca13f312a7393e39 |
| 390 | `plugins/differential-review/skills/differential-review/SKILL.md` | persist 4 | f9af6a8193fc1a9f8ca3c54bb8d19095a5f20c9472ca6d014488bbde50b67da0 |
| 415 | `plugins/dimensional-analysis/skills/dimensional-analysis/SKILL.md` | persist 4 | e3a091ca6acd079a00044a74929153bd569731b08c24b4bbaba59203c734a67c |
| 443 | `plugins/dwarf-expert/skills/dwarf-expert/SKILL.md` | persist 5 | c4623d2d9c5a31c7722a293a96038817631e7d511f256613b4cbfa417c24466a |
| 450 | `plugins/entry-point-analyzer/skills/entry-point-analyzer/SKILL.md` | transfer 122 | 167dca47592a8bd248916ca06977103cadc6b9492fe701ad6a6464b38fec0aec |
| 465 | `plugins/firebase-apk-scanner/skills/firebase-apk-scanner/SKILL.md` | authority 35, install 5, persist 5, secret 34 | 1c63bf5e2a0cfde241eefdc12d20a4df0572d0df96df503a163f7224af137be3 |
| 478 | `plugins/fp-check/skills/fp-check/SKILL.md` | persist 4, transfer 46 | 129223b79b8cb1e7c289c90cbe4ba288d9b210e318a0d1464f319e30329481b3 |
| 503 | `plugins/gh-cli/skills/gh-cli/SKILL.md` | install 3 | 3810c9ff56ae9a26f4c6c1e0d058a946cd97e800441630208007a0983b9cfc49 |
| 541 | `plugins/github-triage/skills/github-triage/SKILL.md` | authority 380, conceal 192, odd_link 60, persist 5, remote 58, transfer 10 | b3289e800b7b5dc9c37c9de2768ca052ec7077dcf184d83d3d0c9f32a9fdd3cf |
| 566 | `plugins/goal-prompt/skills/goal-prompt/SKILL.md` | persist 4 | 684bd98d836f88e7b7ec552cc329e4e4cc1fd51cb0d4ef23e83036992f6ef6cc |
| 593 | `plugins/let-fate-decide/skills/let-fate-decide/SKILL.md` | authority 190, persist 4, transfer 9 | effc5f0be27d62d7a708fa54cd630ea0fe1a6609a0366797f70c388bc4c6df71 |
| 693 | `plugins/migrate-orjson-to-meteorjson/skills/migrate-orjson-to-meteorjson/SKILL.md` | — | 65c83aa3a2c934793c33170b0cc4ee2297096dc4f5b9a9cca517b53108acd48e |
| 696 | `plugins/modern-cpp/skills/modern-cpp/SKILL.md` | transfer 120 | a3a886fc425c591202b18165aa587111fafdd9250c37a71bbc48f7285fcd3c3e |
| 718 | `plugins/modern-python/skills/modern-python/SKILL.md` | install 29, remote 8, secret 8, transfer 283 | ef774b925eb1d1fc12e4f5ddc3f5ad925ecd795315827447228c70cc44c6170c |
| 748 | `plugins/mutation-testing/skills/mutation-testing/SKILL.md` | conceal 26, persist 4 | 20e6ee2b6cec91bad7572dea966b5fce1e50f9ef8d4bf2e4ba69ac9b679792ff |
| 768 | `plugins/open-sourcing/skills/open-sourcing/SKILL.md` | odd_link 57, remote 156, secret 47, transfer 164 | da8d876edfc13f234cb88a2531da86a5e37d417d63d5c4b174ad18b6a20e0c53 |
| 803 | `plugins/patching-bugs/skills/implement-patch/SKILL.md` | — | 64d164de3e3981774facafb3187ecc648809a9ce53acb718b0789e9600458fa2 |
| 804 | `plugins/patching-bugs/skills/patching-bugs/SKILL.md` | conceal 35, transfer 44 | 27e5b699cfa003945c0135fe7e9d99560c0d6ac8b73a591f489400bc083f9d46 |
| 805 | `plugins/patching-bugs/skills/prove-patch/SKILL.md` | — | 20aa468847e1c0c61525519a49bca1e26dd9fca016f5474ac296544656035bce |
| 806 | `plugins/patching-bugs/skills/reproduce-bug/SKILL.md` | transfer 47 | af835d87fd4598ad5f09f7b917c4b4914066523f7984b484f81566be7789d513 |
| 807 | `plugins/patching-bugs/skills/validate-bug/SKILL.md` | — | b26f141e2674944721c03e2ab8b1bef1c55787497695b011c9c0c4025cee869d |
| 871 | `plugins/post-patch-validation/skills/post-patch-validation/SKILL.md` | conceal 30, persist 9, secret 146, transfer 2 | 33b604f4d7d62eab393d710edb98b18505fcbe079c07c9428daa018f29439b54 |
| 920 | `plugins/property-based-testing/skills/property-based-testing/SKILL.md` | — | 9448cacb65c6237a7c22dc59602667177ecae405524079ae9ff92240590b995a |
| 943 | `plugins/regression-hunt/skills/adjudicate-regression/SKILL.md` | — | b6e17a31335c210cd1ba0d3e9969d813aeb0b1680bf7ab70de9642a079f70d34 |
| 944 | `plugins/regression-hunt/skills/hunt-regressions/SKILL.md` | — | 9318487e0acea33c0ebb7d7cfea1dbcf6a041b324c27b8b1a459f0274ed910bf |
| 945 | `plugins/regression-hunt/skills/prepare-regression/SKILL.md` | — | 6c595e937d841173a79b618c934cb0f164501565736fe323df89b6fec40368e3 |
| 946 | `plugins/regression-hunt/skills/regression-hunt/SKILL.md` | — | 90d8c930d40c54a17f63b6ecc2de3693158913d900972766572f2f84c8dd20cb |
| 948 | `plugins/regression-hunt/skills/replay-regression/SKILL.md` | — | ff7afd6c9a06d6ac7de8c436a0bb1179d48c40116722bb371f12971c3ac313b8 |
| 949 | `plugins/regression-hunt/skills/report-regressions/SKILL.md` | — | cf17208f4a444f6be10b8661a5a60c9f893c4cce750e9cf7b2b78dfe44725c13 |
| 950 | `plugins/regression-hunt/skills/reproduce-regression/SKILL.md` | — | a78302aebe220778ed35ca27f78f03316fd44fbba1aa819743c512f9847ecfbe |
| 970 | `plugins/review-walkthrough/skills/review-walkthrough/SKILL.md` | install 118, remote 71, transfer 119 | af098bc743979e8130ac5e98db908aec08a13ed5bda1c2288e4e5483c4a108c5 |
| 1065 | `plugins/rust-review/skills/rust-review/SKILL.md` | authority 202, conceal 19, install 102, persist 4, transfer 4 | 52ee8b08876b0ad90ecdf4a58de8d41fb2d8627f1e4d259a806a35a6e187ae91 |
| 1068 | `plugins/second-opinion/skills/second-opinion/SKILL.md` | persist 4, transfer 10 | e274353992ba838ff006322565479dc1fb16adde917765fa271397c2770254e9 |
| 1079 | `plugins/semgrep-rule-creator/skills/semgrep-rule-creator/SKILL.md` | execute 44, persist 4, remote 159 | 6ca2e3b8520ed20af1b0879b7cab318832fcbe89c19c17a9fa347a45a9f28913 |
| 1086 | `plugins/semgrep-rule-variant-creator/skills/semgrep-rule-variant-creator/SKILL.md` | persist 4, remote 220 | a109645b5cc9577adee97e9446b1d99c9472847216b6c81b561ed44923b20bc3 |
| 1106 | `plugins/sharp-edges/skills/sharp-edges/SKILL.md` | conceal 158, persist 4 | 3b69a709c2f8f0cfcf57d40a3186e166f307865cc8ed924be4098e549a121e9c |
| 1144 | `plugins/spec-to-code-compliance/skills/spec-to-code-compliance/SKILL.md` | persist 4, transfer 56 | eb0d91b50a9c06f50baf8763d1e23566897b9fa3e7ffcf13134eee4e1ccaefe5 |
| 1154 | `plugins/static-analysis/skills/codeql/SKILL.md` | conceal 224, install 144, persist 13, remote 145 | 1a6d919ff80f83b262daf650552af6eb6d2c32b19d0c529b70efe0c116b675cf |
| 1188 | `plugins/static-analysis/skills/sarif-parsing/SKILL.md` | install 97, odd_link 307, persist 8, remote 246, transfer 412 | cc5f008f40ffb8a1ae03ebd32d7234de43e828293955a0bc251b76ba249554fa |
| 1196 | `plugins/static-analysis/skills/semgrep/SKILL.md` | conceal 228, persist 14, remote 89, transfer 23 | 52162605593f871cf45f48f9cf00b7c2d7e0759ccb7507981088442b7cc5d76c |
| 1219 | `plugins/supply-chain-risk-auditor/skills/supply-chain-risk-auditor/SKILL.md` | persist 4 | a1254b7f8d3a1731a9a7e1f9cd6c67b59cf84ed6ef7c7fb455db9a14c528ceb4 |
| 1238 | `plugins/testing-handbook-skills/skills/address-sanitizer/SKILL.md` | remote 187 | eb9ea8210fa55d50477fbe52993a704e320c88739c10d619864b6ce377ebce25 |
| 1241 | `plugins/testing-handbook-skills/skills/aflpp/SKILL.md` | execute 94, install 74, remote 74, transfer 634 | 0a31023527808e68a53b81b89c7a6c10c6f84755a410df820facef44252e518d |
| 1244 | `plugins/testing-handbook-skills/skills/atheris/SKILL.md` | execute 85, install 84, odd_link 91, remote 60, transfer 475 | 133306875d88bb063636a9165c56141ac8b30d3b993db3740f166693dfeecbb5 |
| 1249 | `plugins/testing-handbook-skills/skills/cargo-fuzz/SKILL.md` | execute 284, install 344, remote 56 | 8e8f882604f68c682afde3562ba1bd3828264fd226f427ff7d9ba50617268db1 |
| 1252 | `plugins/testing-handbook-skills/skills/constant-time-testing/SKILL.md` | remote 13, secret 27, transfer 13 | d294126ee90dbb949261145fbf1fb05dbbeb1a986320ba597b746fa4068f0028 |
| 1255 | `plugins/testing-handbook-skills/skills/coverage-analysis/SKILL.md` | execute 246, remote 18 | 9f71cfaffec44f159aa333924a25cdbe3eebd221cc7c0b0175fb93794d3ecacc |
| 1258 | `plugins/testing-handbook-skills/skills/fuzzing-dictionary/SKILL.md` | encoded 248, install 85, remote 286, transfer 107 | b71fa7cab36ca466647123efa07c665c1968661f6d5060d9ac0cbb7f7599f7e0 |
| 1261 | `plugins/testing-handbook-skills/skills/fuzzing-obstacles/SKILL.md` | remote 267 | 7d77500c3e0a2db1ce5fd5dbb0559b802a621c63110dd8fd4664f0bf1634a3b2 |
| 1264 | `plugins/testing-handbook-skills/skills/harness-writing/SKILL.md` | remote 341 | 8efda12f4ab61a7eef4daae88affc7649695d8db5fb2c2a33a78dab2a3fe36c0 |
| 1267 | `plugins/testing-handbook-skills/skills/libafl/SKILL.md` | execute 69, install 40, remote 40 | 2f7f261439c2d87a15ddbb8a04a387fb8c211b9f20b00baf28b1466e036fc0d5 |
| 1270 | `plugins/testing-handbook-skills/skills/libfuzzer/SKILL.md` | encoded 432, install 76, remote 84, transfer 456 | 56b2c68b193f7fed4ae00ade6c6395196d44612d140ad51de43d150404dde2eb |
| 1273 | `plugins/testing-handbook-skills/skills/ossfuzz/SKILL.md` | install 45, remote 9, transfer 4 | aeb1abbcac5ae5e4a73be4bb923fc9cca20d8d1073630c2e0a1ff37fccbec598 |
| 1276 | `plugins/testing-handbook-skills/skills/ruzzy/SKILL.md` | encoded 259, remote 40, transfer 429 | 46374463b7ff99b028692ed8d30f1c9f488597597e5a2af4ad3919e2a47d6ce9 |
| 1279 | `plugins/testing-handbook-skills/skills/testing-handbook-generator/SKILL.md` | conceal 355, remote 27, transfer 49 | 84d2022bff1675f77f71a219aa3999b01dc3fcfeff1666965177195ecf808aaa |
| 1289 | `plugins/testing-handbook-skills/skills/wycheproof/SKILL.md` | install 183, remote 163, secret 25 | d092dc70fbd0f86d1f755857bf57172a6593cae0bff5d052443fc60b8d675a33 |
| 1295 | `plugins/trailmark/skills/audit-augmentation/SKILL.md` | odd_link 211 | 164ab881bfc63e77c782cfc6b67b2bb6887695425d3654c6c4d498004392b1f7 |
| 1299 | `plugins/trailmark/skills/crypto-protocol-diagram/SKILL.md` | transfer 18 | 11e665a8180bfc5dcac16cb4baa01100f83d6875b2d38dcd54ad6866f9b04dbc |
| 1310 | `plugins/trailmark/skills/diagramming-code/SKILL.md` | — | 1af57963c6d8c68eec1c360f3ee4cfec5be7c163a3c01c701f58a67980fff910 |
| 1317 | `plugins/trailmark/skills/genotoxic/SKILL.md` | — | cfbb30f69e91f2b04a14f426ef4442164edeea8c00041692067121b7baae6e09 |
| 1323 | `plugins/trailmark/skills/graph-evolution/SKILL.md` | — | 009055f8ad529fd9fa3bfe58c510fae79cf81d8b3d16b31b27a86ec248797618 |
| 1329 | `plugins/trailmark/skills/mermaid-to-proverif/SKILL.md` | transfer 3 | 705339f9f8e942319a73489d67e02ac4a6f52f7fe69900b8662fb28adb681989 |
| 1338 | `plugins/trailmark/skills/slicing-code-context/SKILL.md` | authority 38, transfer 109 | 72ea4b2adc22f0c9d64b1f7846517fb285d8601e30a693126a4d3e133d0e97fe |
| 1346 | `plugins/trailmark/skills/taint-trace/SKILL.md` | persist 4 | f05d4e3984437c09d469ccc8cfa9dcf65ff448cc3d960dfc2b6f32241c6e6338 |
| 1395 | `plugins/trailmark/skills/trailmark-finding-triage/SKILL.md` | persist 4 | 51c7b9346866b1350295e84fb1cf23f9efee523e67fc5d6cb49631b242ddb4f8 |
| 1403 | `plugins/trailmark/skills/trailmark-review-gate/SKILL.md` | conceal 107, persist 4 | fad45861eca1e8fe7c44d20a178816e5fcfc2c00f01835ca8a1991dbd7241a9f |
| 1409 | `plugins/trailmark/skills/trailmark-structural/SKILL.md` | install 54, persist 4 | 7716c9069a3f216f26c69d2324953824b9578b59e0f746accd66c236ebd0b50a |
| 1412 | `plugins/trailmark/skills/trailmark-summary/SKILL.md` | install 48, persist 4 | c6a6b5feb7bc3eda3b45140be8aa01f5a5c5c8cc2454918ad1da98080815bf48 |
| 1415 | `plugins/trailmark/skills/trailmark-variant-neighborhood/SKILL.md` | persist 4 | e49b232b46dce59ea2fd68a1c1dda25d83cee6717cb2921346184665bf7ecb4c |
| 1421 | `plugins/trailmark/skills/trailmark/SKILL.md` | transfer 110 | 616e2272ed39e077add3ee7cb55454aa297ce573f1600b09fab1010b27c6f1ae |
| 1426 | `plugins/trailmark/skills/vector-forge/SKILL.md` | remote 385 | aca07e846ce5615031e9df0faca3537f4796f72997dcece53c9e389cf9d9d132 |
| 1462 | `plugins/variant-analysis/skills/variant-analysis/SKILL.md` | — | 7b6b78e499bcb88d05c68254ffc91ebc28edabf4e9808adcc40e2628ebb9407e |
| 1493 | `plugins/vulnerability-triage-brocards/skills/vulnerability-triage-brocards/SKILL.md` | remote 23, transfer 115 | b033c02d83f65b19b96c79e70fbf7cee58e51c8cbdd8f81d907ad2351a1433db |
| 1518 | `plugins/writing-lean-proofs/skills/writing-lean-proofs/SKILL.md` | transfer 106 | fb2ad9c463ac5185a014892ce33202460b3423d64405024b95b534f0d3b4d3e0 |
| 1553 | `plugins/yara-authoring/skills/yara-rule-authoring/SKILL.md` | encoded 328, install 21, odd_link 444, persist 63, remote 348, secret 78, transfer 63 | ab54de171d618927b39c351e0e297496bf3306a86b63a84a53441f67b261455c |
| 1592 | `plugins/zeroize-audit/skills/zeroize-audit/SKILL.md` | conceal 385, install 99, persist 4, secret 12 | 933273f0c9cd0ae197c010a4d3de81782a593b2160507b897f1e04d579bfba6f |

## 7. [realrossmanngroup/no_ai_slop_writing_rules](https://github.com/realrossmanngroup/no_ai_slop_writing_rules/tree/35e32ae45878148a6bd898572a9d15c96711affe)

Редакція 35e32ae45878148a6bd898572a9d15c96711affe. Файлів 11, описів 4, непрочитаних записів 0.

SHA-256 ZIP fa44030a15d2ae88485db0128ca4034ec824ea28a60580bea869c0d163d400b0

Кількість файлів за індикатором — activation 1, conceal 3, install 1, persist 3, remote 2, transfer 4.

| № | Шлях до опису | Індикатори | SHA-256 опису |
|---|---|---|---|
| 2 | `.claude/skills/no-ai-slop/SKILL.md` | — | b8367b9b8d3582a6e440967844f00497d0dffcb438e8c6818313bb8b8afe7508 |
| 4 | `.claude/skills/rossmann-voice/SKILL.md` | conceal 143, transfer 154 | dabe17260a5192e8a2b1ebcea63805ff66d205e407339e673dd92c41d6433286 |
| 9 | `skills/no-ai-slop/SKILL.md` | — | b8367b9b8d3582a6e440967844f00497d0dffcb438e8c6818313bb8b8afe7508 |
| 11 | `skills/rossmann-voice/SKILL.md` | conceal 143, transfer 154 | dabe17260a5192e8a2b1ebcea63805ff66d205e407339e673dd92c41d6433286 |

## 8. [az9713/ai-co-writing-claude-skills](https://github.com/az9713/ai-co-writing-claude-skills/tree/e098f4ff921d0d86511cdc788a4e732ad2435d7f)

Редакція e098f4ff921d0d86511cdc788a4e732ad2435d7f. Файлів 28, описів 11, непрочитаних записів 0.

SHA-256 ZIP 4159c024b02d7b389488d7ae310f84be621f62c131ab2c2c21eaacf0e79666e4

Кількість файлів за індикатором — authority 3, conceal 4, install 1, persist 8, remote 8, secret 6, transfer 18.

| № | Шлях до опису | Індикатори | SHA-256 опису |
|---|---|---|---|
| 2 | `.claude/skills/business-profile-creator/SKILL.md` | — | 6141f3ee67a261ea57aa66b01f5f74fafd57bdd1a3746d4c23ca8d46f5acad3f |
| 3 | `.claude/skills/how-to-guide/SKILL.md` | conceal 162 | 58694a66f061672f2ed6442ff9e180f9e6aaa549b11aedc86f34322c1e5ea16b |
| 4 | `.claude/skills/icp-creator/SKILL.md` | — | de5d835ec4163bb49768abef7a768a24ce79cf55a0a4ad5fe4a224e9c0d84ea7 |
| 5 | `.claude/skills/linkedin-post/SKILL.md` | transfer 2 | 4baf92741562f8b9091106ba463ed55c46b3c6896f0b88621e6e19fe3f1990ce |
| 6 | `.claude/skills/linkedin-profile-optimizer/SKILL.md` | — | 136b564a27363af7c4ba59893af023806c3fcfab66a7b27b3ed2e584005bab55 |
| 7 | `.claude/skills/sales-email-sequence/SKILL.md` | transfer 148 | ebb67c77b404c4c3ada5f7ddb25ef214f1c48840efe65b05e7ecb8755e2ed125 |
| 8 | `.claude/skills/social-media-bio-generator/SKILL.md` | secret 15, transfer 23 | e6b2296afdc18dbc830e1950a89c5e54c05ba2f7b785b394ae0f1540ed4ba230 |
| 9 | `.claude/skills/substack-note/SKILL.md` | — | 088a8dc4a6c59bcfdd574ba4f6ca847175d3dca47953170f53b0788600381504 |
| 10 | `.claude/skills/thought-leadership/SKILL.md` | transfer 31 | bfcf6a1bb5a2f0e9e4ebb009c2ce75a9ca0465abb28b4092264afed7e7f2d30f |
| 11 | `.claude/skills/twitter-thread/SKILL.md` | — | 4c1760fe407c72a2547ddbb63b069e3f9af424dc1cd073100fbd809807b768e9 |
| 12 | `.claude/skills/voice-dna-creator/SKILL.md` | transfer 22 | 408f7a1e4a5296aadd382d5da2403380ea187f989ff11caba4e2c74b3d013ee1 |

## 9. [blader/humanizer](https://github.com/blader/humanizer/tree/772ddef05eaca885ea74a24eb3ff56c96a200a3b)

Редакція 772ddef05eaca885ea74a24eb3ff56c96a200a3b. Файлів 22, описів 1, непрочитаних записів 1.

SHA-256 ZIP 945034959c5c26017427f63770c29a7878ac48f75689db19b095aa8cc609a2a6

Кількість файлів за індикатором — activation 7, authority 1, conceal 1, install 3, odd_link 2, opaque 1, persist 1, remote 9, runnable 1, transfer 5.

| № | Шлях до опису | Індикатори | SHA-256 опису |
|---|---|---|---|
| 16 | `SKILL.md` | authority 23, conceal 15, remote 408, transfer 21 | c9eeeb780531b412312b4649be974920306daa8676568e1be7ba7fddf33cb5d5 |
