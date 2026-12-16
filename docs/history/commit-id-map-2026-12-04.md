# Commit IDs before and after the 2026-12-04 history rewrite

On 2026-12-04 the published history was rewritten to remove `Co-Authored-By: Claude` lines
from commit messages. File contents, authors and dates are unchanged; the commits below (and
everything after them) got new IDs. Commit IDs quoted in older records (STATUS.md, runbooks,
release notes, image labels, commit messages) are the old ones: look them up here.

The four build-base tags (`archive/codex/assistant-runtime`, `daily-limit-runtime`,
`run-order-runtime`, `readable-answers-runtime`) still point at their original commits,
because the API build checks its base image against those exact commits. Five commits
behind them keep their original messages.

| Date | Old | New | Subject |
|---|---|---|---|
| 2026-11-23 | `dbb076b73d4a43b9533ea7c1addb564120847254` | `5d47ae12c4c821c528a6b6ef71101a34a0e475c9` | build(deps): bump next |
| 2026-11-26 | `4d9a739efaed12656b5205192ced7f3680d3cd0c` | `d13ae4f6ecf6dd28a35473edbfa749f04ab1ced8` | Archive component-era evidence and slim the working tree |
| 2026-11-26 | `84feb5f3c4c5e2f2cea564d27bff817fa779f83a` | `df670328afd44b93bbfca5172b9b9a77dd615fa2` | fix(ci): match PostgreSQL 16 backup clients on main |
| 2026-11-27 | `062fa7a815a3630725ea3af221a1d5d6203c34b7` | `f35eb1424259a3cc1538e4e123dfb95590a25ab8` | test(v1): declare LongWaitNotice on the typed activity module |
| 2026-11-27 | `3e354238ad20395d91616e276236be6f7a85b421` | `2dad8d4e7531b0e497a63db0f08653c606edb3b0` | feat(v1): Report a problem link and support contact |
| 2026-11-27 | `479a2244472344d5e08429741148ff9334ce0555` | `c20f78bf38d539e906625fded3005f1e3b34b4e8` | fix(v1): recheck identity quietly on focus instead of reloading the app |
| 2026-11-27 | `4fb6a39bef0a73b983f03fa2a5e58ee8b53f6039` | `e55a8b85a630fdc982a5ed42ebc9cfc86ed7e04f` | Record readable UI beta rollout and qualify generation 76 dispatch |
| 2026-11-27 | `7fc5861c799964995815f0ab317c293fe7554532` | `918670348b41124569421032d9c1b26fa9ffdef7` | Record support-contact beta rollout and qualify generation 78 dispatch |
| 2026-11-27 | `80f9cbdf22532f27f7c0b29d28216068b5ee449b` | `3467cff43b8763951a6daa79c717c2994ead2422` | feat(research): guided start, conversation chooser and plainer labels |
| 2026-11-27 | `8686f6a084114c0cbd9587dbacb6a55e60022cd3` | `9ea61c2f430d5031075220a692286253ffbc7a96` | feat(research): readable answers shown inline in the chat |
| 2026-11-27 | `88378b04741b3f67e91bc995291e741d80c30868` | `973e9b4d42e7cdf2f3caf85c3cbe0f3025134a39` | Record verified readable-answers API candidate image [skip ci] |
| 2026-11-27 | `96edce47ff2c67038ab0b291a8e2715a3efece22` | `c277e368a65e137a9bb564539f78bd633d83ebe5` | feat(v1): hide unfinished sections and explain long waits |
| 2026-11-27 | `b7e56235bbee45037e0a80d7a497960990b82004` | `b189de1d48eae8b1df533cae562387f04650ea14` | feat(catalogue): one collection picker, readable names, simpler filters |
| 2026-11-27 | `c437f96e111723be2d0b53535bbfe5be6dbc8084` | `f0e09dbdecf1eb1ca21ce371faf0588384522dc4` | feat(deploy): one-file overlay packager for readable answer templates |
| 2026-11-27 | `d4a64a881694756150c2a99941471f591f248037` | `eef15fe98862cf466ad96a40904cb976057ede11` | docs: record readable-answers image live on controller and serving [skip ci] |
| 2026-11-27 | `e44552c9a311272e1be55b0c28d23f30f0628811` | `c17d0027a9530bd9aa50acc4d73d78bb605924a1` | docs: start-here guide, one-page status and usable-beta plan [skip ci] |
| 2026-11-27 | `e489b9adc013760a915f7c1a43ce64fa77681672` | `b8615ed3e8c32b019a16090ad9bd247e10bdcbdd` | Record readable-answers API rollout and qualify it for manual dispatch |
| 2026-11-27 | `f2c1541f46027d01b4ab4890bd9c579dd85f85ab` | `d8ee81f371130914bd3bf73da7f8fbfa6bb3bf5b` | Record wait-notice beta rollout and qualify generation 77 dispatch |
| 2026-11-28 | `361e8066aa9cd2a7a7d2c151225fe023bd233f90` | `1918896996100d89bcb8c4e8d38366989cbe0dc4` | Record signed-in readable answer on the live beta [skip ci] |
| 2026-11-29 | `28c71181f7a203e3d9be993015de1e89f3a81643` | `e9c4e4d4574b4b569b7d2e340775289adac35428` | Record signed-in check of serving gen 80 and the run-order finding [skip ci] |
| 2026-11-29 | `455faef08297c478ac8e4fcb67504e12ab904fda` | `6a5916551563ed01155903c53909cdadae02dac4` | Record answers-view frontend rollout (serving gen 80) and qualify it for manual dispatch [skip ci] |
| 2026-11-29 | `9057116b014fbe9b4598cc6d85b2ef692f824b82` | `da8d1c353330a9fa3dc3c7f12610d40741543075` | feat(v1): follow the newest question in answers, distinguish repeated questions, plain row-preview wording |
| 2026-11-30 | `13602353122e211ef34564eb86c86703cad2ba67` | `0a32943d1d70b6ecfab29a1e9a98be01c7f26085` | wip: table-bound CTD and metagenome counts (needs controller fingerprint review; do not deploy) |
| 2026-11-30 | `185791df44064cfedd8aa73d95e44fcf9261e97e` | `a0825d0a2a30bbe7d2b8e614d342d2343e09fa1b` | feat(v1): guided question builder for the questions Research supports |
| 2026-11-30 | `234be1f0952b9effe02a726c26ca5dc77c6669cf` | `2d48fad6ec23409b69ed946557539a944e56bfa0` | docs: record the live result for starter question 8 [skip ci] |
| 2026-11-30 | `31b3f48825a6b74b0917a12d037f5e28c19e9ca5` | `7e1e7a7bfb9b78233bed2c983ef8e3bf891272ea` | Record signed-in check of the live question order [skip ci] |
| 2026-11-30 | `699759cfe9fa74c18dcae67c1f5817af5debc353` | `87229835bf38e9e4dcf8e954c3c375c0c6f08a19` | feat(v1): rolling daily limits on new questions and answers, with a clear limit message |
| 2026-11-30 | `74229cbbe82a8b7ae13516d032b1d9c9ba84bab9` | `aad7cb1403018c1cc690f73e6adb324ecab06e71` | Record run-order rollout (controller gen 12, serving gen 81) and qualify it for manual dispatch [skip ci] |
| 2026-11-30 | `839a4109150835068a75c5e98f299c8c0d4aa7cb` | `45438d1304909e5d51fd2b460bed2666085af6cd` | fix(b3): record the readable-answers supersession in the B3 packager |
| 2026-11-30 | `83fe34bb2bd4eca981c564ae525dccbb8ae2926e` | `e940c437b7c36ec8263b45db65785019e23d532a` | docs: draft starter questions and unsupported question types |
| 2026-11-30 | `8477b2caba4bdc1c157fec04c1541c889ee3d46e` | `ad820640766c929d8eb5e6ad53c76bc17ce2ceef` | build: package daily limits on the live run-order API image |
| 2026-11-30 | `9f61bb6ba240c3c2e8e6dc2d10a5ffb816d5b83e` | `ea5de1348e4bed4f014706dce04022ce8f45a524` | Record eDNA label fix (serving gen 83) and qualify it for manual dispatch [skip ci] |
| 2026-11-30 | `a0686e14166e60fff59d77accb551b1333cd9239` | `5b9330636d40e86950a2eb85acb1379e293ee627` | Record first live guided question: count matched, answer view problems found [skip ci] |
| 2026-11-30 | `b825065af5ef00c2ec448b66d60bbb037ef1c955` | `39d2745584d1bafb69b76fc89a4963e35677ca16` | docs: record question format, daily limit and speed findings |
| 2026-11-30 | `c3650fadebaff19e39e9f4ccf2ba32087852c6c0` | `64f86deee730dc52017917a0612e8ef6507fa979` | fix(v1): mark answers as eDNA only for eDNA records or queries, not scope names |
| 2026-11-30 | `c440655b3abf08d3e5d182e7b0a7ed5211292c62` | `aebfbb5e25c73bcf8c59baf6f6631f9219ceab55` | fix(v1): list questions by creation time; newest page first, shown oldest to newest |
| 2026-11-30 | `d3b63c85a6b8aacd02bf9969b76bef203b467779` | `ca31e8c869221109169f69da2e9ec56bc68b6cbb` | feat(v1): mark eDNA as inventory only in the catalogue and answers |
| 2026-11-30 | `edf14b2fa5a95c81d0c0057c4fa108f3a7e72062` | `59871c954aa1addfd6f274e70bfa872070e010cc` | Record daily-limit rollout (controller gen 13, serving gen 82) and qualify it for manual dispatch |
| 2026-12-02 | `033b3d14091b38ce90faabc6aa8f8f6fe66ee60c` | `e9c63ba6fbabb049a88b8c616bfe4f7ff06ea296` | Slim API packager: removed files are checked by path |
| 2026-12-02 | `07e2b19141220e5e1f36ae77d5d138eb97f3ccd2` | `8f50265a38188e113c79cad66d40c5820027fa63` | Untrack a local benchmark test committed by mistake (file kept on disk) |
| 2026-12-02 | `0864e89ca3c80b267425d489fbe368c08aee1ef0` | `9f55feb4c5782d4084e5281a573a770fa70c72bb` | Status: chat source links live at generation 95 |
| 2026-12-02 | `1042af0b835c8d8800293b322025ee60aa535025` | `aec32339c349f4e9874af8140fecc5e2aa0e7a8c` | feat(v1): one combined Context Catalog with a timeline, a real map and plain dataset pages |
| 2026-12-02 | `156673f9f4a0ac3437d95f44af253a5c0713d107` | `6eee673cfb5ab0b08cb220fa571addc3ccc721f0` | Slim API packager: check the live image's 186-file inventory |
| 2026-12-02 | `16104419ee5964a57a924afb63b4cc25ee5e6fab` | `91620bf175849808bbd2d4261a1724a583f58a1b` | build: package the chat assistant on the live daily-limit API image |
| 2026-12-02 | `163d0dde0e63ab8061a4089ee8b6f60cc9e26215` | `2be6f06aa88482d2c40a86fdad946cee484ef202` | Remove a regenerated file from the deleted C18 harness |
| 2026-12-02 | `169e62ae6d8d48d0caac049f9ecd0ce6837d6c4f` | `7d5976fc007c2193e3fad9085ad4bc95cc0145fa` | fix(v1): keep an opened source record when the catalogue picks its data version |
| 2026-12-02 | `1bee40dc1bfa496130844b42f7d79d502e85c64a` | `e3525712a833d704c8cd78c7497d67c30dcaca46` | feat(v1): link chat sources to their source records |
| 2026-12-02 | `205b12592e58318a8f1aefc9f1eced77f32458d2` | `b5b1de1fed873c3f884ea505af0a3c2d36e5a9bf` | style: satisfy ruff in the assistant tests and packager |
| 2026-12-02 | `250a7f8ee72b4d23da40d898f3a90b84ef22beca` | `3a06b0c7462b1a1b7e3b1652a8216b4e4bf38819` | Status: old research cloud resources deleted |
| 2026-12-02 | `25cac5eef748c939e2a9441c7bce9d1b9871da84` | `86e16583f16774b6b25dbbba94f5cbd6666e6665` | feat(v1): save assistant chats to each account |
| 2026-12-02 | `295188fe737e216f94bc4534d8774ecb4cfc2233` | `f3ffe2457c909e81dd02dbac8d1739fcd2799c1e` | ci: run backend and frontend jobs only when their files change |
| 2026-12-02 | `2adaa89e5deada25b0fd1c18aa711e86c2b387b1` | `def0b5015d4bbf7cfe14f00a78f0fe42d89191c2` | Status: multiple saved chats live at generation 88 |
| 2026-12-02 | `33902046a4de572726703c70fb47b9514dc2fdbe` | `195db0e1f7298744f51a9a2d0ca608059f90add9` | Status: slim API live at generation 87 |
| 2026-12-02 | `431a215a41ef6b91e6e82240bd36eb0d6877ae16` | `82b199bc140df509b2c3323a02a92a887dec9bd1` | feat(v1): chat assistant replaces Research: streaming API, proxy and chat page |
| 2026-12-02 | `4e7049c6596bf413a8912958734b77a4bc24eb91` | `52d041ea33cd2962b59cc29737fd1af08f070017` | build(frontend): stop copying the legacy CSV helper, which the production graph no longer uses |
| 2026-12-02 | `56e9f6fa2fcbb89bccb43efae1dadeb36535c90a` | `73b4c974b1ae6f1eca278e0d621d9219b120ec51` | Record generations 85 and 86: Research cleanup, usage logging, landing and home pages [skip ci] |
| 2026-12-02 | `5e04770d65eda02491b19fc48214c645335eaafb` | `4513450c4889fcf6e86878c6f0856a6bdf9e7e77` | feat(v1): plain-language provenance cards from a reviewed source register |
| 2026-12-02 | `67fda38c36f334a51f2ce22d1ae67e31f7b64f71` | `e5f1196da451c7bfa3108fe3b85e62e4cb528365` | refactor(v1): remove the old Research workspace; log assistant usage to stdout |
| 2026-12-02 | `6e4b715c3c4b688f1318d751aa0fe4eee38f8f72` | `63a6d676d76d5255bd8ed2176a888ed3d1a790c3` | feat(v1): multiple saved chats with rename, archive and delete |
| 2026-12-02 | `754751521a801722fe8b45f292bd3c53c5ddc8cb` | `96f518de03dbd025357231429a2315ece77e41a0` | docs: note when CI jobs now run |
| 2026-12-02 | `8e77e09dcaf5cef4ba0bf3ab2b3b3533945f874c` | `55ede5296f803c65d8607e4f5b1e36cd87df9b49` | feat(assistant): daily area SST tool and the first full COP17 run (19 of 19 answered) |
| 2026-12-02 | `96b06ba7d836d95ea215577fb45760f9fab7719d` | `d003270507fff595e83e5e5e6ed18b7139d9886d` | feat(assistant): faster answers, data-only places and distances, daily area SST series |
| 2026-12-02 | `a9cb827f2bf25fe2f8b2a86d664b4242603f3176` | `823fa53b10713733293d789069a55f60efabd81e` | feat(assistant): data build, MUR SST lookup, read-only tools and a tool-calling chat assistant |
| 2026-12-02 | `adc63f1ea09771e83e23cb27a81ac22cd2559130` | `95c0edac67a5c9dd5dda024a63f7117a42468e64` | feat(v1): public landing page and a signed-in home page |
| 2026-12-02 | `af8fd1837b8a2754b1edcdbdbd281e1dbd799d88` | `6d0f647c2c7b93190fd35d759d25a2fcb3cd838e` | Status: combined Context Catalog live at generation 98 |
| 2026-12-02 | `ba7bea4228015abd742aa1b99d40e20335dac5ee` | `27e9b15fa74557f50848507905e74b44bd02ff47` | Status: provenance cards live at generation 92 |
| 2026-12-02 | `c66e02687bf7822688238acd64a55574710f045f` | `709f814c80116d84dbd05eb2ff62ff89c22b34aa` | Status: saved chats per account live at generation 90 |
| 2026-12-02 | `c89564007aeeda36cfd28924b30fdb4950b3a27d` | `933d629dbc9482cf4f980256d8651c0789ad0455` | Remove the old research backend; the API now serves sign-in, the catalogue and the chat assistant |
| 2026-12-02 | `d6f3cfe22b2ae88a2fca4f352def64a2a5706410` | `4f767b25af0a34e108fca284871d77ba09bb1783` | Record chat assistant rollout (serving gen 84) and live check |
| 2026-12-02 | `d969cf6e6e12cab9c8dfa9548b322808e54a7a29` | `9af1ccbb83b5245715388712ebe3587df97482b7` | fix(v1): let catalogue summary polls wait for the build |
| 2026-12-03 | `040c54ca290a25a298a18fd61653e423609229da` | `27554f98802538ae1e4eb60f154203d5538af786` | Merge remote-tracking branch 'origin/main' into claude/loving-gates-444c09 |
| 2026-12-03 | `04794f9050d96a35b71a639ce0e2d473109e110c` | `941e5d59d11eea996db52859e5bc1695c3f92cc7` | Merge pull request #159 from jarondlk/chore/remove-streamlit-archive |
| 2026-12-03 | `092ed8326a732ea65cb77c2ff33a6265efc7b17c` | `c20116636566590ede4461467e5d50fde0731652` | chore: HTTP redirect, clean redirect locations, CodeQL triage, research login script |
| 2026-12-03 | `0c0018e2dcb71dbf43dc7609d51d829fb51be8d1` | `1717aca1d5c08c1ed474c8d789ee93fb2e896140` | docs: repository audit of Dec 3; refusal check recognises two more phrasings |
| 2026-12-03 | `14edba40680a2e28663e734d54bd51d2f1b5d375` | `4bdff7ab38dd1726a227d259650c8faf84c71db5` | Merge pull request #162 from jarondlk/ui/audit-polish |
| 2026-12-03 | `18a555405738448689b2e00e80d7be3ad7fcc80e` | `2b362c408900b3fc4c0491c3f338701ac7976f76` | Merge pull request #148 from jarondlk/release/v1-into-main |
| 2026-12-03 | `1a2acf9d44db1729268d3e40c4ce7b9043989bed` | `e8a343d7f8de8661215a6f4a9c43155d9990a051` | Merge pull request #152 from jarondlk/docs/apex-signed-in |
| 2026-12-03 | `202afbe5ce125c6caf855bedc6810e878384856c` | `4fc466e96473cc4ee9fd6b12e118e1638f1f38fc` | evaluation: full run with the harder set (208 questions) and the operator script for the cloud job |
| 2026-12-03 | `213490982c581dfd8f466f2e5bf1767a36a6cb62` | `71d93ae1b3754f333ab15dac9476df6c882999d6` | Status: correct the admin rollback note |
| 2026-12-03 | `24ae2cfbd9f548d899e0376d0cc9dd9e96a5ceee` | `a3a37f8d5e8a6be4fcf8517ddef73a211ceb48a2` | Merge pull request #156 from jarondlk/chore/redirect-cleanup |
| 2026-12-03 | `277e742addd554c5427a06d2ed352cb38e928cda` | `8896844226386d8a80fd71ff624a526298947c3b` | docs: record removal of the unused beta. OAuth redirect URI |
| 2026-12-03 | `2996b2a41cf490a865bed8682d7481991b7607c4` | `e6821983412827f5bfa84baca0c83d98e010d88f` | docs: v1.0.0 on main, generation 109, domain-move runbook |
| 2026-12-03 | `35d29724bd94348a126c8336874af59a1a1cdad7` | `6d6d6d298de9e78553470499caa5afc345a0c6f4` | feat(v1): the site can serve from oceaninfobio.com as well as beta.oceaninfobio.com |
| 2026-12-03 | `35ee5a1720f0d2ca4dae99905ea2f174b9969b0e` | `6ad8aebe4020bfde3f81207a8954481e27d8fa17` | feat(v1): system evaluation of retrieval and answers for administrators |
| 2026-12-03 | `3ffbbc991cd18495853cd581fc36f3d45c02bdc2` | `6eff670e4f8cc34d46db86f97dc6597368551e86` | build(deps): bump the github-actions group across 1 directory with 3 updates |
| 2026-12-03 | `40874a6a9e15c5e5997ddc9d9fbad39c771d34bd` | `d3dcd393cc6117d3da40bbac505cbe66c213a948` | Merge pull request #163 from jarondlk/docs/deploy-uiaudit |
| 2026-12-03 | `44d44596afc862e1dd31c3fc02ec92d12fd9d43f` | `ee495d00f19f4f98d0cd59e8baecfc3ff8fbdf26` | fix(v1): record each account's last sign-in and fill in its name |
| 2026-12-03 | `4620a39350473904ed88da28f904cfbcebcb3fd2` | `787660d76e0989edb0c6a0e2ff04be059015b864` | docs: record generation 112 (UI audit fixes) deployment |
| 2026-12-03 | `483664eb5ad631472cdbe82fd9bca217971a231b` | `64efd0769b69bc90f99894664e3c2c52b74dc968` | feat(v1): ship the catalogue summary with the release so the overview loads at once |
| 2026-12-03 | `4e9728027dba7932703833e9e3cda6ae2a1323ac` | `8d469cd9484565cfad14491c20735fe80c400df0` | test: resolve the near-future expiry claim at run time, not collection time |
| 2026-12-03 | `5c3de7c62588e9e2544a7b507ed20af9bf7f38ee` | `fbf8c0a775652ea2930d2a6bc010d0b9c3eabeeb` | build(v1): copy slim API files one layer per folder |
| 2026-12-03 | `5f3307443af2a399f1ecf7294538b83e717ea5e0` | `33cd0bcb8e4e006bfbd32b91c6caef8e768eff4d` | Merge main (legacy v0.7.8-legacy) into OCEAN v1 |
| 2026-12-03 | `607271a4121d8dcffaaee129e97317c2f91ef8dd` | `0fc5700ddcac0ad31ce71da901c8b7ec419a22ce` | Merge pull request #157 from jarondlk/chore/oauth-beta-removed |
| 2026-12-03 | `647993e37e64c3fc4999360cb8f9138d7009b321` | `f461e302dffea18f1bed34e4d04b2e377400aa6b` | feat(legacy): LEGACY_LLM_FEATURES=off turns off model-backed features |
| 2026-12-03 | `6580166df908884594ab605dbc8fd393aba02697` | `edb461517b2acc7a15590b0922b5df538e6a9c02` | Status: People & access deployed at generation 102, waiting for migration 0023 |
| 2026-12-03 | `66519a80e72570fcbf9440aa72f5ee7cd38e1c68` | `f0e1122e0c967e1173e92f60f34e7d5a063e5823` | test: Postgres integration expects migration head 20261203_0023 |
| 2026-12-03 | `6afe40d2b8b86da91f46e40a0a1537c0a4708bdc` | `76bc1b265b5f671518667e4c4e8e17a19f343f70` | ui: fix sign-in, failure states and accessibility found in the v1 UI audit |
| 2026-12-03 | `6bffaddd7162d00b6dcd0a49c09e041f83794f02` | `d51e2546b1946814db5fe8070f71d52b99dc67fd` | docs: record gcp branch removal and resolved PRs into main |
| 2026-12-03 | `74e9f6a1fa0f4fb33584e4985b51cf300bc850eb` | `ff1a69ca466c03604abbfb9be04aa797227bcba2` | deps: patch certifi, pyasn1 and opentelemetry-api; API overlay installs changed pins |
| 2026-12-03 | `7c4b57c84246f1ed41adc06c3cc3b1cb74cbdd55` | `29b1b9b4f993cfcef44221bfc8f6025c9a76d583` | docs: link the legacy-removal PR from the beta plan |
| 2026-12-03 | `7dd2ef6248fab3d5a1137ce3273c2e9f38f7e2f9` | `32dcec2d13e2253caa3931ac4f05c65b8e1c47b8` | feat(v1): People & access admin page with invitations |
| 2026-12-03 | `83fffd48b50885faa5c936004ad9ed823ae0ee66` | `773a9c1270f44b91094f7116e53dd4424bc399bd` | Merge pull request #150 from jarondlk/docs/v1-release |
| 2026-12-03 | `84dca0fd18cde79c58848fa15f3c636eafe676d8` | `dceb7d93eb625b960342b3c37b269abe3475d85b` | Merge pull request #154 from jarondlk/docs/gcp-cleanup-2 |
| 2026-12-03 | `86fe3529d08e55c4a944f681e676df6ec61352b9` | `7987cea43baf4a6539fe5f595fbb5b38327bdf5c` | Status: generation 108 patches certifi, pyasn1 and opentelemetry-api |
| 2026-12-03 | `89ef65bfc7ddd52bd467440a5bffc5b8e76f3c0d` | `7ccb644e333e0d46dd9e4fa7c9ef6516bbea6fce` | build(deps): bump the frontend-routine group across 1 directory with 12 updates |
| 2026-12-03 | `95f329f7f86576864d1b21774394f609d3ada2ff` | `b0a075a8da1a82f1600356837b3828b66605b206` | Merge pull request #143 from jarondlk/dependabot/github_actions/github-actions-172faa061d |
| 2026-12-03 | `99f69a01b05491bb5cbd8e942087cd34c167c161` | `d1cbdd69bfd788e60474e8dba0fc719c22bf2619` | docs: record owner decisions on reviews, first users and evaluation schedule |
| 2026-12-03 | `a05a7877c767dfc2353d44a7b844a49549ac5fd8` | `627e08b97e3a7ee1e0c1527f5e5a7fa52bf44db3` | chore: remove archived Streamlit app and its dependency set; Pillow 13 in analysis set |
| 2026-12-03 | `a09034f461085552ea9f8ef1626b0f4b7ff7b646` | `8c6e833277991739c71ac630e9830efd173ad883` | docs: drop help text; put evaluation refusal fix and major upgrades on hold |
| 2026-12-03 | `a1f993c871ac5c98cf11446f9beb78295e3702b2` | `cc189b16d13e1c98fffc68ec2ca1b41e7479a5c4` | test: fix lint errors that failed CI on overhaul since Dec 2 |
| 2026-12-03 | `a21e2cbeeb236030cb9049e55af84b21e1ee321d` | `9847b79fa86cd51ebefc186f3e5ad967368e62ed` | Status: harder evaluation set live at generation 105 |
| 2026-12-03 | `a3618bcc5b40af117da071befaf4cb85575ab0d9` | `1bd771d91ac340d7c43a0cfd3685931037b49033` | Merge pull request #145 from jarondlk/dependabot/npm_and_yarn/frontend/frontend-routine-2bb7d39db4 |
| 2026-12-03 | `a44d1eca7c3dddd9190314b2cf7e7b13ec3c10d1` | `00963b2dbcbb52becde5d733720aaa2e8c6ea586` | Remove code the OCEAN v1 app no longer needs |
| 2026-12-03 | `a4f9f8b2cf29069e6150890f7dc9188a0a904c00` | `3c0f2f6ea94a1076efcfe290a50254ddb77f3349` | docs: record the second Dec 3 GCP cleanup (legacy tags, Onagawa, beta images and revisions) |
| 2026-12-03 | `a5f57aa800b376ac7de1f9d897bb512735ed1cad` | `236241651e940b9d2187eed6663ac24095a25866` | docs: record removal of the research controller database login |
| 2026-12-03 | `a86981b61f05c54529066fc744540c70798341a0` | `0cd10a1c65fa7f127ff0493f76eb6943784c20a6` | Merge pull request #146 from jarondlk/legacy/no-llm |
| 2026-12-03 | `aba8b2376d70201b4166d70d30ca4ec1904a38fb` | `d7911eeca66a1ac3501fbb301c422a897a6b85b8` | Merge pull request #151 from jarondlk/docs/apex-cutover |
| 2026-12-03 | `b45c19afa0e356ce9f57a8111e5c2b005f0799fd` | `efb4da78b09f8eddd467ba9c8365e92b3848f6a0` | Merge pull request #142 from jarondlk/fix/ci-postgres16-clients |
| 2026-12-03 | `b6e05cc68d23f9319a8a5f3b59a8c4b8e8c5f692` | `bcd179fecb2260252aede1d14ba749bca2dade14` | feat(v1): harder evaluation questions and a cloud-ready evaluation runner |
| 2026-12-03 | `b9567c7bd54181e3b6baf5c308f77be0a4f90159` | `98c6ef1650862afefd187684a533d4e792615323` | Status: stored catalogue summary live at generation 99 |
| 2026-12-03 | `bc244c79c450651d584fb45aace30a5525dc92bb` | `312ac7ee78281fee501595f31c60fc4ec871b237` | Status: system evaluation live at generation 104 |
| 2026-12-03 | `bd411f07527a61014899317b9cf389916b1108eb` | `5802a8c52e60f1ee267e0f2b5e4311ea33f4fece` | docs: front-door docs describe today's chat-assistant beta |
| 2026-12-03 | `be03ac0002733a9e4d424d2b2c252387bcf79268` | `f9090bc7dd83f24f2c081422146c256b8b4cbba4` | Merge pull request #153 from jarondlk/docs/gcp-cleanup |
| 2026-12-03 | `be9107dd74e130975a5fccf3a21d509fd274121b` | `186b8a69039774465749549eecb7c0325d27b479` | Status: system evaluation runs as a beta Cloud Run job (generation 106) |
| 2026-12-03 | `c0b79e512e480bef0002d65c89da9c265bbf3edc` | `0d28e8c8c0334b035a3ec3eb0c8f791f838dfe2f` | feat(v1): live answer-time estimate in the chat |
| 2026-12-03 | `c58375a263f5d73e668e54c0d2c68812c712fbd0` | `adab2ddd96b2f7aa2d2de628f079c37ea7c9b498` | Status: last sign-in recorded at generation 103 |
| 2026-12-03 | `c883b134a70f93e189827ab8366a39d60a9be7f2` | `2c4cef0ddc6e2756500c2c94aeb7b4c9bcc3d696` | Status: People & access live after migration 0023 |
| 2026-12-03 | `c88b3599dba1145019c24894dca3d488cf6eccd4` | `9f6d6b05642a62c9ae38e78d6401bd1a2fa0aef7` | fix(v1): let the browser transport reach the admin routes |
| 2026-12-03 | `d13e5b0c94294522a98d4059f089d2c1a298d6e9` | `574c43976f479b786564c8d52bb11054df416317` | Merge pull request #149 from jarondlk/domain/apex-origin |
| 2026-12-03 | `d3314c5235afa1dde18b776061d160b01ac1a912` | `a417fc758a3f6c33d6ab28e366502ea5649caa75` | docs: record the Dec 3 GCP cleanup (research leftovers, COP17 demo, C23 project) |
| 2026-12-03 | `d43632095a390de9e2fb7badf8fc950c5661bc81` | `20f6164c73b654f5c98600d4f1870a7bb9684f10` | docs: record the move to oceaninfobio.com; packaged defaults use the apex |
| 2026-12-03 | `e0f909f3c5e611fd3d86c2e10755cd361ac20a72` | `33b303b38ae8355baf26e5324e3019a74bd04c9d` | docs: signed-in check of oceaninfobio.com and legacy. passed |
| 2026-12-03 | `e522e8cf134fef5bfbace755139e081d3a29e450` | `7f222afae1fc787d14ed865f7be6c50e3b0b779d` | Status: chat answer-time estimate live at generation 107 |
| 2026-12-03 | `eea3c7296c0363573e8cfc896644c2ead50f5ce2` | `31b0c7d1007b0f5ee8418f1172dadd9e85d1e906` | Merge pull request #160 from jarondlk/docs/owner-decisions |
| 2026-12-03 | `f09c0e9864d2c5e92e3c1a09fbee479b28cc2ee7` | `71b7c7eb5668eaed7ddf208da84fadb41e77579b` | Merge pull request #158 from jarondlk/chore/research-login-dropped |
| 2026-12-03 | `f1b9c554dcc1ce936e58822bd5353aaadcca5b84` | `daf6fa3dcc3b987d49eafc20545d9db763c90916` | Merge pull request #155 from jarondlk/chore/remove-legacy-code |
| 2026-12-03 | `f5bbaeac5d0dc85ae09a89f42e590887d213221c` | `ee41e2c1e5774da27118f3739f39669d356444b3` | evaluation: first full system evaluation run (132 questions, gemini-3.8-flash) |
| 2026-12-03 | `fa157aed26c8bd992c8ab0f59424e99e6117ea6e` | `b1fe7b43468a67c3f2b09b6f6fef26dbfe856aae` | Merge pull request #161 from jarondlk/docs/hold-items |
| 2026-12-03 | `fd7793b87b381bddbc4559021eab24b8ce260d4f` | `d67c626a91fd72f04093dc0430c0d29a58cd5b3d` | docs: record branch cleanup; archive tags keep unmerged branch tips |
| 2026-12-04 | `06955ed314e6e6f1b0f560ed9aac897e71c3d94d` | `60856f7f1679e139d039396468e545f52ae0ef13` | Merge branch 'main' into docs/deploy-edna |
| 2026-12-04 | `16997c46996de7b668ef3df1eb7e3c7b109dc936` | `0a019ae9b7c0eae9152e1d014d201faccbe18a02` | feat: eDNA site and taxon pages, charts and maps in answers, data release notes |
| 2026-12-04 | `36caae9391395f975e794db38919aa484b0bff40` | `9353c84f323f68263e186890b7388b4a91c9874d` | Merge pull request #168 from jarondlk/docs/eval-job-image |
| 2026-12-04 | `3edc6d74f9bdf94aaa3fb1a432d256ffb3fbebb9` | `fa380d26777698522711804e4f48ae4a47979eba` | Merge pull request #166 from jarondlk/docs/deploy-edna |
| 2026-12-04 | `4ffa75a1c24878131053a51df71a986676ac73e2` | `e4bb795bddd46bb6d62350c579d3af4d17615dc0` | docs: record generation 113 (eDNA pages, answer charts, release notes) deployment |
| 2026-12-04 | `51703896b6103cd24570ec202bbbd80459e023fe` | `ef7c9641348a16e22ad1692587d75fa2ceeee6e9` | ops: record dev environment setup |
| 2026-12-04 | `53c769fe2cf415de32a5c0eb06ddc4a730d1df45` | `f857ae1d42bae5831e66f23b2313102b09d05a9f` | Merge pull request #164 from jarondlk/feat/edna-pages-figures |
| 2026-12-04 | `6e84979779f780aecb8e9fcd0b3a975f50712a98` | `7990ab97e16397e4f21adbff7f4b1bb4497d9a53` | Merge branch 'ops/dev-environment' into ops/dev-database |
| 2026-12-04 | `777517f0b658fa2b29789bc5de94affc8276386d` | `020f244cbb212772391f27e8f90204d2a48bdfc8` | ops: set up the dev database with its own roles and an owner invitation |
| 2026-12-04 | `9bf4b57e53fa6dbe1e3898278b6ffa5a652936be` | `60b8a122d9bb2c0dd7dff244cea71706f3562c77` | Merge pull request #170 from jarondlk/ops/dev-database |
| 2026-12-04 | `9d0b33f4f89820de8915ce51ae07703ad42390cb` | `0dd152392b129f76174d5a62e7750ed221531035` | Merge branch 'main' into ops/dev-database |
| 2026-12-04 | `a80ea1d7337dd32721e2df81ba57a376aefb6873` | `ea345640d31cab7c1c9be0a97f90b052959320d5` | fix(deploy): check API base images against the address they were built with |
| 2026-12-04 | `b9d896d61e5ae56fd7172cad1249d1e9de416cfa` | `d1a459a160b4eb0ba7047a929fd603ccaa584834` | test: stub the eDNA release notes in the hosting runtime bridge test |
| 2026-12-04 | `bbbd9ed4981ea855ee2a546aeb9ec5a0f2748c74` | `ca4e8cf1d0e787e98599b6798c560b28f67b05c1` | Merge pull request #165 from jarondlk/fix/api-packager-base-origin |
| 2026-12-04 | `bfdc0127c69ba74d255c0c97356af4ddf949ef6c` | `231d28f5f10ea81ffa35ab35f09e44d99587c992` | fix: lint and CodeQL findings in the dev service renderer |
| 2026-12-04 | `c2cb9c9e19b801063efda00b11665628b18e1af8` | `2a1af1f35ed9449fcb8dfc878dce6c8c1e8c630d` | Merge pull request #169 from jarondlk/ops/dev-environment |
| 2026-12-04 | `dd814e94cfc7de9fbfaea4617fd4a44c28956aea` | `748947489b3c98c07f8f1a0ea6b58cffc8e5f9e6` | Merge pull request #167 from jarondlk/docs/readme-v1 |
| 2026-12-04 | `e06c73c780af2baa6be4275ee4c9e5b8691da5ee` | `46cd48bd263d3e1deb698225c04e5d6b0762812e` | ops: prepare a dev site at dev.oceaninfobio.com |
| 2026-12-04 | `e552ca33b9289655ebaf236fe221951ea8cbf367` | `ed97ffeee828e400159dddff91f8154be5b1b377` | docs: rewrite README for OCEAN v1 on oceaninfobio.com |
| 2026-12-04 | `fc8422b617d20d8a98d81b02370c08745bb85570` | `a3af177b4f7a23e4137ab8a1938ee1ab825418da` | docs: evaluation job now uses the generation 113 API image |
