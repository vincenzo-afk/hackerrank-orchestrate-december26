# Evaluation report

- Requests evaluated: **500** (from `marketing_requests.csv`)
- Verdicts: **500 PASS / 0 FAIL**
- Header matches contract: **True**
- One plan per request (coverage, no duplicates): **True**
- Byte-identical across two runs: **True** (sha256 `d2e4a6b2c89c0fbd…`)
- Narrator: `groq`

## What each verdict checks

- **Evidence**: trace shows the brief and the request's own scopes were retrieved; the request is cited (an uncited brief is noted, not failed); cited; every cited ID exists, belongs to this request where scoped, and was reported on or before `as_of`; each funded placement cites its own outcome and secondary reports.
- **Reasoning**: reported spend, qualifying outcomes, cost and secondary rate for funded placements match an independent recomputation from raw snapshots; analyzed comparisons exist, touch this request's deliveries and list the recorded arms; element credit only when audience, placement and offer were held fixed; proposed tests have a null ID, a decision rule naming the secondary metric, and consistent cost/budget fields; creative recommendations cite sources.
- **Decision**: allocations reconcile to the budget; only eligible own scopes and client ads; scope caps and active ad limits respected; every funded placement has a settled primary outcome and a settled secondary result that meets the limit; no better passing ad left unfunded in a funded scope while room remained; held budget always comes with a proposed test.

## Per-case verdicts

| case_id | Verdict | Evidence | Reasoning | Decision | Relevant steps |
| --- | --- | --- | --- | --- | --- |
| case_36 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1379'] deliveries=2<br>1 allocation(s) totalling $125; 0 comparison(s); 7 cited source(s) |
| case_37 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_655', 'scope_656'] deliveries=3<br>2 allocation(s) totalling $100; 0 comparison(s); 13 cited source(s) |
| case_38 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_329', 'scope_330'] deliveries=3<br>1 allocation(s) totalling $145; 0 comparison(s); 11 cited source(s) |
| case_41 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_140', 'scope_141'] deliveries=3<br>1 allocation(s) totalling $135; 1 comparison(s); 12 cited source(s) |
| case_43 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_333'] deliveries=2<br>1 allocation(s) totalling $160; 0 comparison(s); 9 cited source(s) |
| case_44 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1380'] deliveries=2<br>1 allocation(s) totalling $125; 0 comparison(s); 7 cited source(s) |
| case_46 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1081', 'scope_1082', 'scope_1083'] deliveries=4<br>1 allocation(s) totalling $135; 0 comparison(s); 11 cited source(s) |
| case_47 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_177', 'scope_178'] deliveries=3<br>1 allocation(s) totalling $135; 1 comparison(s); 12 cited source(s) |
| case_48 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_173', 'scope_174'] deliveries=3<br>1 allocation(s) totalling $130; 1 comparison(s); 12 cited source(s) |
| case_49 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_666', 'scope_667', 'scope_668', 'scope_669'] deliveries=4<br>1 allocation(s) totalling $150; 0 comparison(s); 14 cited source(s) |
| case_50 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_287', 'scope_288'] deliveries=3<br>2 allocation(s) totalling $115; 1 comparison(s); 11 cited source(s) |
| case_52 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_191', 'scope_192', 'scope_193'] deliveries=4<br>1 allocation(s) totalling $150; 1 comparison(s); 17 cited source(s) |
| case_54 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_336', 'scope_337'] deliveries=3<br>1 allocation(s) totalling $71; 0 comparison(s); 12 cited source(s) |
| case_55 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_338', 'scope_339'] deliveries=3<br>1 allocation(s) totalling $60; 1 comparison(s); 13 cited source(s) |
| case_57 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1084', 'scope_1085', 'scope_1086'] deliveries=4<br>1 allocation(s) totalling $145; 0 comparison(s); 11 cited source(s) |
| case_58 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_241', 'scope_242', 'scope_243'] deliveries=4<br>1 allocation(s) totalling $120; 2 comparison(s); 15 cited source(s) |
| case_59 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_340', 'scope_341'] deliveries=3<br>1 allocation(s) totalling $135; 0 comparison(s); 12 cited source(s) |
| case_60 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_342', 'scope_343', 'scope_344'] deliveries=3<br>1 allocation(s) totalling $150; 0 comparison(s); 12 cited source(s) |
| case_61 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1087', 'scope_1088'] deliveries=3<br>1 allocation(s) totalling $140; 0 comparison(s); 11 cited source(s) |
| case_62 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_674', 'scope_675'] deliveries=2<br>1 allocation(s) totalling $62; 0 comparison(s); 10 cited source(s) |
| case_63 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_345', 'scope_346'] deliveries=3<br>1 allocation(s) totalling $62; 0 comparison(s); 13 cited source(s) |
| case_64 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1089', 'scope_1090'] deliveries=3<br>1 allocation(s) totalling $120; 0 comparison(s); 11 cited source(s) |
| case_65 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_347', 'scope_348'] deliveries=3<br>1 allocation(s) totalling $135; 0 comparison(s); 10 cited source(s) |
| case_67 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_349', 'scope_350'] deliveries=3<br>1 allocation(s) totalling $155; 0 comparison(s); 10 cited source(s) |
| case_68 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1092', 'scope_1093'] deliveries=3<br>1 allocation(s) totalling $125; 1 comparison(s); 11 cited source(s) |
| case_70 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_351'] deliveries=2<br>1 allocation(s) totalling $125; 0 comparison(s); 9 cited source(s) |
| case_71 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1094', 'scope_1095'] deliveries=3<br>1 allocation(s) totalling $150; 2 comparison(s); 15 cited source(s) |
| case_72 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1097', 'scope_1098'] deliveries=3<br>1 allocation(s) totalling $120; 1 comparison(s); 11 cited source(s) |
| case_73 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1099', 'scope_1100', 'scope_1101'] deliveries=4<br>1 allocation(s) totalling $125; 0 comparison(s); 11 cited source(s) |
| case_74 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_352'] deliveries=2<br>1 allocation(s) totalling $160; 0 comparison(s); 9 cited source(s) |
| case_75 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1102', 'scope_1103'] deliveries=3<br>1 allocation(s) totalling $130; 0 comparison(s); 12 cited source(s) |
| case_76 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_353', 'scope_354'] deliveries=3<br>1 allocation(s) totalling $135; 0 comparison(s); 9 cited source(s) |
| case_77 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_167', 'scope_168'] deliveries=3<br>1 allocation(s) totalling $120; 1 comparison(s); 12 cited source(s) |
| case_78 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1104', 'scope_1105'] deliveries=3<br>1 allocation(s) totalling $125; 2 comparison(s); 14 cited source(s) |
| case_80 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_221', 'scope_222'] deliveries=3<br>1 allocation(s) totalling $140; 2 comparison(s); 12 cited source(s) |
| case_81 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_355'] deliveries=2<br>1 allocation(s) totalling $155; 0 comparison(s); 9 cited source(s) |
| case_82 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1381', 'scope_1382'] deliveries=2<br>2 allocation(s) totalling $125; 1 comparison(s); 12 cited source(s) |
| case_83 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_356', 'scope_357'] deliveries=3<br>1 allocation(s) totalling $77; 1 comparison(s); 12 cited source(s) |
| case_85 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_213', 'scope_214'] deliveries=3<br>1 allocation(s) totalling $130; 1 comparison(s); 12 cited source(s) |
| case_86 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1106', 'scope_1107'] deliveries=3<br>1 allocation(s) totalling $160; 2 comparison(s); 15 cited source(s) |
| case_87 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_360'] deliveries=2<br>1 allocation(s) totalling $65; 0 comparison(s); 8 cited source(s) |
| case_88 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_289', 'scope_290'] deliveries=3<br>2 allocation(s) totalling $149; 1 comparison(s); 13 cited source(s) |
| case_89 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_154', 'scope_155'] deliveries=3<br>1 allocation(s) totalling $150; 1 comparison(s); 12 cited source(s) |
| case_90 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_683', 'scope_684', 'scope_685'] deliveries=6<br>1 allocation(s) totalling $125; 0 comparison(s); 17 cited source(s) |
| case_91 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_313', 'scope_314'] deliveries=3<br>2 allocation(s) totalling $147; 1 comparison(s); 11 cited source(s) |
| case_93 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1108', 'scope_1109'] deliveries=3<br>1 allocation(s) totalling $155; 2 comparison(s); 14 cited source(s) |
| case_94 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_689', 'scope_690', 'scope_691', 'scope_692'] deliveries=4<br>1 allocation(s) totalling $150; 0 comparison(s); 14 cited source(s) |
| case_99 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1110', 'scope_1111', 'scope_1112'] deliveries=4<br>1 allocation(s) totalling $145; 0 comparison(s); 11 cited source(s) |
| case_100 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1383', 'scope_1384'] deliveries=3<br>2 allocation(s) totalling $160; 1 comparison(s); 14 cited source(s) |
| case_101 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1113', 'scope_1114'] deliveries=3<br>1 allocation(s) totalling $135; 0 comparison(s); 13 cited source(s) |
| case_102 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_361'] deliveries=2<br>1 allocation(s) totalling $130; 0 comparison(s); 9 cited source(s) |
| case_103 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1115', 'scope_1116'] deliveries=3<br>1 allocation(s) totalling $130; 1 comparison(s); 12 cited source(s) |
| case_106 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1118', 'scope_1119'] deliveries=3<br>1 allocation(s) totalling $150; 1 comparison(s); 11 cited source(s) |
| case_107 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_160', 'scope_161'] deliveries=4<br>1 allocation(s) totalling $160; 2 comparison(s); 14 cited source(s) |
| case_109 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_366', 'scope_367'] deliveries=3<br>1 allocation(s) totalling $67; 1 comparison(s); 13 cited source(s) |
| case_111 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_370', 'scope_371'] deliveries=3<br>1 allocation(s) totalling $130; 0 comparison(s); 11 cited source(s) |
| case_112 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_204', 'scope_205'] deliveries=3<br>1 allocation(s) totalling $120; 1 comparison(s); 12 cited source(s) |
| case_113 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_311', 'scope_312'] deliveries=3<br>2 allocation(s) totalling $109; 1 comparison(s); 11 cited source(s) |
| case_114 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_372'] deliveries=2<br>1 allocation(s) totalling $160; 0 comparison(s); 9 cited source(s) |
| case_115 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_704', 'scope_705'] deliveries=2<br>1 allocation(s) totalling $125; 0 comparison(s); 10 cited source(s) |
| case_116 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_373', 'scope_374', 'scope_375'] deliveries=3<br>1 allocation(s) totalling $150; 0 comparison(s); 12 cited source(s) |
| case_117 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_706', 'scope_707', 'scope_708'] deliveries=6<br>1 allocation(s) totalling $135; 0 comparison(s); 17 cited source(s) |
| case_118 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_376'] deliveries=2<br>1 allocation(s) totalling $77; 0 comparison(s); 8 cited source(s) |
| case_119 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_377', 'scope_378'] deliveries=3<br>1 allocation(s) totalling $65; 1 comparison(s); 13 cited source(s) |
| case_121 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_319', 'scope_320'] deliveries=3<br>2 allocation(s) totalling $122; 1 comparison(s); 11 cited source(s) |
| case_122 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_325', 'scope_326'] deliveries=3<br>2 allocation(s) totalling $139; 1 comparison(s); 11 cited source(s) |
| case_123 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_217', 'scope_218'] deliveries=3<br>1 allocation(s) totalling $135; 1 comparison(s); 12 cited source(s) |
| case_124 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_381', 'scope_382'] deliveries=3<br>1 allocation(s) totalling $72; 1 comparison(s); 13 cited source(s) |
| case_126 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1120', 'scope_1121'] deliveries=3<br>1 allocation(s) totalling $145; 2 comparison(s); 15 cited source(s) |
| case_127 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1122', 'scope_1123'] deliveries=3<br>1 allocation(s) totalling $145; 2 comparison(s); 15 cited source(s) |
| case_128 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_133', 'scope_134'] deliveries=3<br>1 allocation(s) totalling $125; 1 comparison(s); 12 cited source(s) |
| case_129 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_383'] deliveries=2<br>1 allocation(s) totalling $70; 0 comparison(s); 8 cited source(s) |
| case_131 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1125', 'scope_1126'] deliveries=3<br>1 allocation(s) totalling $125; 1 comparison(s); 11 cited source(s) |
| case_132 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1127', 'scope_1128'] deliveries=3<br>1 allocation(s) totalling $125; 0 comparison(s); 11 cited source(s) |
| case_133 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1129', 'scope_1130', 'scope_1131'] deliveries=4<br>1 allocation(s) totalling $130; 0 comparison(s); 11 cited source(s) |
| case_134 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_142', 'scope_143'] deliveries=3<br>1 allocation(s) totalling $135; 1 comparison(s); 12 cited source(s) |
| case_135 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_384', 'scope_385'] deliveries=3<br>1 allocation(s) totalling $135; 0 comparison(s); 10 cited source(s) |
| case_138 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_295', 'scope_296'] deliveries=3<br>2 allocation(s) totalling $135; 1 comparison(s); 13 cited source(s) |
| case_139 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_386'] deliveries=2<br>1 allocation(s) totalling $80; 0 comparison(s); 8 cited source(s) |
| case_140 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1132', 'scope_1133', 'scope_1134'] deliveries=4<br>1 allocation(s) totalling $145; 0 comparison(s); 11 cited source(s) |
| case_141 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_387', 'scope_388'] deliveries=3<br>1 allocation(s) totalling $135; 0 comparison(s); 11 cited source(s) |
| case_142 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1135', 'scope_1136', 'scope_1137'] deliveries=4<br>1 allocation(s) totalling $160; 0 comparison(s); 11 cited source(s) |
| case_143 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1385', 'scope_1386'] deliveries=2<br>2 allocation(s) totalling $145; 1 comparison(s); 12 cited source(s) |
| case_145 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_389', 'scope_390'] deliveries=3<br>1 allocation(s) totalling $125; 0 comparison(s); 12 cited source(s) |
| case_147 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_391', 'scope_392'] deliveries=3<br>1 allocation(s) totalling $130; 0 comparison(s); 11 cited source(s) |
| case_148 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_721', 'scope_722'] deliveries=2<br>1 allocation(s) totalling $60; 0 comparison(s); 10 cited source(s) |
| case_149 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_393'] deliveries=2<br>1 allocation(s) totalling $120; 0 comparison(s); 9 cited source(s) |
| case_150 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_723', 'scope_724'] deliveries=3<br>2 allocation(s) totalling $97; 0 comparison(s); 14 cited source(s) |
| case_151 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_394', 'scope_395'] deliveries=3<br>1 allocation(s) totalling $155; 0 comparison(s); 11 cited source(s) |
| case_152 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1138', 'scope_1139', 'scope_1140'] deliveries=4<br>1 allocation(s) totalling $150; 0 comparison(s); 11 cited source(s) |
| case_153 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_309', 'scope_310'] deliveries=3<br>2 allocation(s) totalling $153; 1 comparison(s); 11 cited source(s) |
| case_155 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_398', 'scope_399'] deliveries=3<br>1 allocation(s) totalling $155; 0 comparison(s); 10 cited source(s) |
| case_156 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_725', 'scope_726'] deliveries=3<br>2 allocation(s) totalling $97; 0 comparison(s); 14 cited source(s) |
| case_157 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1141', 'scope_1142'] deliveries=3<br>1 allocation(s) totalling $130; 0 comparison(s); 11 cited source(s) |
| case_158 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1387'] deliveries=2<br>1 allocation(s) totalling $155; 0 comparison(s); 7 cited source(s) |
| case_160 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1144', 'scope_1145'] deliveries=3<br>1 allocation(s) totalling $135; 1 comparison(s); 11 cited source(s) |
| case_161 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_208', 'scope_209', 'scope_210'] deliveries=4<br>1 allocation(s) totalling $125; 2 comparison(s); 15 cited source(s) |
| case_162 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1146', 'scope_1147'] deliveries=3<br>1 allocation(s) totalling $155; 0 comparison(s); 13 cited source(s) |
| case_164 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_400', 'scope_401'] deliveries=3<br>1 allocation(s) totalling $120; 0 comparison(s); 12 cited source(s) |
| case_165 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1388', 'scope_1389'] deliveries=2<br>2 allocation(s) totalling $125; 1 comparison(s); 12 cited source(s) |
| case_166 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_223', 'scope_224'] deliveries=3<br>1 allocation(s) totalling $145; 1 comparison(s); 12 cited source(s) |
| case_168 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_404', 'scope_405'] deliveries=3<br>1 allocation(s) totalling $72; 1 comparison(s); 13 cited source(s) |
| case_169 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_732', 'scope_733', 'scope_734'] deliveries=6<br>1 allocation(s) totalling $120; 0 comparison(s); 17 cited source(s) |
| case_170 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1149', 'scope_1150'] deliveries=3<br>1 allocation(s) totalling $140; 1 comparison(s); 11 cited source(s) |
| case_171 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1151', 'scope_1152'] deliveries=3<br>1 allocation(s) totalling $145; 0 comparison(s); 11 cited source(s) |
| case_172 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_406', 'scope_407'] deliveries=3<br>1 allocation(s) totalling $77; 1 comparison(s); 13 cited source(s) |
| case_173 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_735', 'scope_736', 'scope_737'] deliveries=6<br>1 allocation(s) totalling $145; 0 comparison(s); 17 cited source(s) |
| case_175 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_741', 'scope_742', 'scope_743'] deliveries=6<br>1 allocation(s) totalling $130; 0 comparison(s); 17 cited source(s) |
| case_176 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1154', 'scope_1155'] deliveries=3<br>1 allocation(s) totalling $160; 1 comparison(s); 11 cited source(s) |
| case_177 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_408'] deliveries=2<br>1 allocation(s) totalling $125; 0 comparison(s); 9 cited source(s) |
| case_178 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_744', 'scope_745', 'scope_746'] deliveries=6<br>1 allocation(s) totalling $120; 0 comparison(s); 17 cited source(s) |
| case_179 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_409', 'scope_410'] deliveries=3<br>1 allocation(s) totalling $125; 0 comparison(s); 11 cited source(s) |
| case_180 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_411', 'scope_412'] deliveries=3<br>1 allocation(s) totalling $125; 0 comparison(s); 11 cited source(s) |
| case_182 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_307', 'scope_308'] deliveries=3<br>2 allocation(s) totalling $133; 1 comparison(s); 11 cited source(s) |
| case_183 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_749', 'scope_750', 'scope_751'] deliveries=6<br>1 allocation(s) totalling $125; 0 comparison(s); 17 cited source(s) |
| case_184 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_196', 'scope_197'] deliveries=3<br>1 allocation(s) totalling $155; 2 comparison(s); 12 cited source(s) |
| case_188 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1156', 'scope_1157'] deliveries=3<br>1 allocation(s) totalling $150; 0 comparison(s); 13 cited source(s) |
| case_189 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_415', 'scope_416'] deliveries=3<br>1 allocation(s) totalling $130; 0 comparison(s); 9 cited source(s) |
| case_190 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1158', 'scope_1159', 'scope_1160'] deliveries=4<br>1 allocation(s) totalling $135; 1 comparison(s); 12 cited source(s) |
| case_191 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_756', 'scope_757'] deliveries=2<br>1 allocation(s) totalling $75; 0 comparison(s); 10 cited source(s) |
| case_192 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1161', 'scope_1162'] deliveries=3<br>1 allocation(s) totalling $150; 2 comparison(s); 15 cited source(s) |
| case_193 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1163', 'scope_1164', 'scope_1165'] deliveries=4<br>1 allocation(s) totalling $135; 1 comparison(s); 12 cited source(s) |
| case_195 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1390', 'scope_1391'] deliveries=3<br>2 allocation(s) totalling $150; 1 comparison(s); 14 cited source(s) |
| case_196 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_198', 'scope_199'] deliveries=3<br>1 allocation(s) totalling $160; 1 comparison(s); 12 cited source(s) |
| case_197 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_417', 'scope_418'] deliveries=3<br>1 allocation(s) totalling $69; 0 comparison(s); 12 cited source(s) |
| case_198 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1166', 'scope_1167', 'scope_1168'] deliveries=4<br>1 allocation(s) totalling $160; 0 comparison(s); 11 cited source(s) |
| case_199 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_419', 'scope_420'] deliveries=3<br>1 allocation(s) totalling $125; 0 comparison(s); 10 cited source(s) |
| case_200 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_200', 'scope_201'] deliveries=3<br>1 allocation(s) totalling $160; 1 comparison(s); 12 cited source(s) |
| case_201 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_760', 'scope_761'] deliveries=3<br>2 allocation(s) totalling $115; 0 comparison(s); 14 cited source(s) |
| case_202 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_421', 'scope_422'] deliveries=3<br>1 allocation(s) totalling $125; 0 comparison(s); 10 cited source(s) |
| case_205 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1392', 'scope_1393'] deliveries=3<br>2 allocation(s) totalling $140; 1 comparison(s); 14 cited source(s) |
| case_207 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1394', 'scope_1395'] deliveries=2<br>2 allocation(s) totalling $120; 1 comparison(s); 12 cited source(s) |
| case_208 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_766', 'scope_767', 'scope_768'] deliveries=6<br>1 allocation(s) totalling $145; 0 comparison(s); 17 cited source(s) |
| case_209 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_425', 'scope_426'] deliveries=3<br>1 allocation(s) totalling $130; 0 comparison(s); 9 cited source(s) |
| case_210 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_427', 'scope_428'] deliveries=3<br>1 allocation(s) totalling $62; 1 comparison(s); 12 cited source(s) |
| case_211 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_769', 'scope_770', 'scope_771'] deliveries=6<br>1 allocation(s) totalling $125; 0 comparison(s); 17 cited source(s) |
| case_212 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_772', 'scope_773'] deliveries=3<br>2 allocation(s) totalling $112; 0 comparison(s); 14 cited source(s) |
| case_213 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_774', 'scope_775', 'scope_776'] deliveries=6<br>1 allocation(s) totalling $135; 0 comparison(s); 17 cited source(s) |
| case_214 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_777', 'scope_778', 'scope_779'] deliveries=6<br>1 allocation(s) totalling $120; 0 comparison(s); 17 cited source(s) |
| case_215 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_780', 'scope_781', 'scope_782'] deliveries=6<br>1 allocation(s) totalling $160; 0 comparison(s); 17 cited source(s) |
| case_216 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1169', 'scope_1170'] deliveries=3<br>1 allocation(s) totalling $160; 2 comparison(s); 15 cited source(s) |
| case_217 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1171', 'scope_1172', 'scope_1173'] deliveries=4<br>1 allocation(s) totalling $120; 0 comparison(s); 11 cited source(s) |
| case_218 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_429', 'scope_430'] deliveries=3<br>1 allocation(s) totalling $160; 0 comparison(s); 11 cited source(s) |
| case_219 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_137', 'scope_138', 'scope_139'] deliveries=4<br>1 allocation(s) totalling $130; 2 comparison(s); 15 cited source(s) |
| case_221 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1396', 'scope_1397'] deliveries=2<br>2 allocation(s) totalling $130; 1 comparison(s); 12 cited source(s) |
| case_222 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_171', 'scope_172'] deliveries=3<br>1 allocation(s) totalling $125; 1 comparison(s); 12 cited source(s) |
| case_224 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1398', 'scope_1399'] deliveries=3<br>2 allocation(s) totalling $120; 1 comparison(s); 14 cited source(s) |
| case_225 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_431', 'scope_432'] deliveries=2<br>1 allocation(s) totalling $75; 0 comparison(s); 9 cited source(s) |
| case_226 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_433', 'scope_434'] deliveries=3<br>1 allocation(s) totalling $155; 1 comparison(s); 11 cited source(s) |
| case_227 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_435'] deliveries=2<br>1 allocation(s) totalling $77; 0 comparison(s); 8 cited source(s) |
| case_228 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1174', 'scope_1175'] deliveries=3<br>1 allocation(s) totalling $145; 2 comparison(s); 15 cited source(s) |
| case_229 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1177', 'scope_1178'] deliveries=3<br>1 allocation(s) totalling $135; 1 comparison(s); 11 cited source(s) |
| case_231 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_438', 'scope_439'] deliveries=3<br>1 allocation(s) totalling $140; 0 comparison(s); 11 cited source(s) |
| case_232 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_440', 'scope_441'] deliveries=3<br>1 allocation(s) totalling $67; 1 comparison(s); 12 cited source(s) |
| case_233 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_301', 'scope_302'] deliveries=3<br>2 allocation(s) totalling $171; 1 comparison(s); 11 cited source(s) |
| case_234 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_787', 'scope_788', 'scope_789'] deliveries=6<br>1 allocation(s) totalling $145; 0 comparison(s); 17 cited source(s) |
| case_235 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_442', 'scope_443'] deliveries=3<br>1 allocation(s) totalling $65; 1 comparison(s); 12 cited source(s) |
| case_236 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1179', 'scope_1180'] deliveries=3<br>1 allocation(s) totalling $130; 1 comparison(s); 13 cited source(s) |
| case_237 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1181', 'scope_1182'] deliveries=3<br>1 allocation(s) totalling $135; 1 comparison(s); 14 cited source(s) |
| case_238 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_444'] deliveries=2<br>1 allocation(s) totalling $130; 0 comparison(s); 9 cited source(s) |
| case_240 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1183', 'scope_1184', 'scope_1185'] deliveries=4<br>1 allocation(s) totalling $125; 0 comparison(s); 11 cited source(s) |
| case_241 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1186', 'scope_1187'] deliveries=3<br>1 allocation(s) totalling $140; 2 comparison(s); 14 cited source(s) |
| case_242 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1188', 'scope_1189'] deliveries=3<br>1 allocation(s) totalling $130; 0 comparison(s); 11 cited source(s) |
| case_243 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_447', 'scope_448'] deliveries=3<br>1 allocation(s) totalling $155; 0 comparison(s); 11 cited source(s) |
| case_244 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_146', 'scope_147'] deliveries=3<br>1 allocation(s) totalling $140; 1 comparison(s); 12 cited source(s) |
| case_245 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_449', 'scope_450'] deliveries=3<br>1 allocation(s) totalling $150; 0 comparison(s); 12 cited source(s) |
| case_246 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1190', 'scope_1191'] deliveries=3<br>1 allocation(s) totalling $125; 2 comparison(s); 15 cited source(s) |
| case_247 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_451', 'scope_452'] deliveries=3<br>1 allocation(s) totalling $53; 0 comparison(s); 12 cited source(s) |
| case_249 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_792', 'scope_793', 'scope_794'] deliveries=6<br>1 allocation(s) totalling $130; 2 comparison(s); 22 cited source(s) |
| case_250 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_175', 'scope_176'] deliveries=3<br>1 allocation(s) totalling $130; 1 comparison(s); 12 cited source(s) |
| case_251 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_235', 'scope_236'] deliveries=3<br>1 allocation(s) totalling $160; 1 comparison(s); 12 cited source(s) |
| case_253 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_453'] deliveries=2<br>1 allocation(s) totalling $145; 0 comparison(s); 9 cited source(s) |
| case_254 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_454'] deliveries=2<br>1 allocation(s) totalling $80; 0 comparison(s); 8 cited source(s) |
| case_255 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_797', 'scope_798', 'scope_799'] deliveries=6<br>1 allocation(s) totalling $135; 0 comparison(s); 17 cited source(s) |
| case_256 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_800', 'scope_801'] deliveries=3<br>2 allocation(s) totalling $95; 0 comparison(s); 13 cited source(s) |
| case_257 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1192', 'scope_1193'] deliveries=3<br>1 allocation(s) totalling $140; 0 comparison(s); 11 cited source(s) |
| case_258 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_802', 'scope_803'] deliveries=3<br>2 allocation(s) totalling $105; 1 comparison(s); 13 cited source(s) |
| case_260 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_457', 'scope_458'] deliveries=3<br>1 allocation(s) totalling $60; 1 comparison(s); 12 cited source(s) |
| case_261 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_804', 'scope_805'] deliveries=3<br>2 allocation(s) totalling $95; 0 comparison(s); 13 cited source(s) |
| case_263 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_459', 'scope_460'] deliveries=3<br>1 allocation(s) totalling $67; 1 comparison(s); 12 cited source(s) |
| case_264 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1400', 'scope_1401'] deliveries=2<br>2 allocation(s) totalling $140; 1 comparison(s); 12 cited source(s) |
| case_265 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_808', 'scope_809'] deliveries=3<br>2 allocation(s) totalling $110; 0 comparison(s); 14 cited source(s) |
| case_266 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_810', 'scope_811'] deliveries=3<br>2 allocation(s) totalling $100; 0 comparison(s); 14 cited source(s) |
| case_267 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1194', 'scope_1195'] deliveries=3<br>1 allocation(s) totalling $120; 0 comparison(s); 11 cited source(s) |
| case_268 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1196', 'scope_1197'] deliveries=3<br>1 allocation(s) totalling $130; 2 comparison(s); 15 cited source(s) |
| case_270 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_812', 'scope_813', 'scope_814'] deliveries=6<br>1 allocation(s) totalling $135; 0 comparison(s); 17 cited source(s) |
| case_272 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_463', 'scope_464'] deliveries=3<br>1 allocation(s) totalling $125; 0 comparison(s); 10 cited source(s) |
| case_273 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1198', 'scope_1199', 'scope_1200'] deliveries=4<br>1 allocation(s) totalling $125; 0 comparison(s); 11 cited source(s) |
| case_274 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1201', 'scope_1202', 'scope_1203'] deliveries=4<br>1 allocation(s) totalling $120; 0 comparison(s); 11 cited source(s) |
| case_275 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_257', 'scope_258'] deliveries=3<br>1 allocation(s) totalling $130; 1 comparison(s); 11 cited source(s) |
| case_276 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1204', 'scope_1205'] deliveries=3<br>1 allocation(s) totalling $120; 0 comparison(s); 11 cited source(s) |
| case_277 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1206', 'scope_1207', 'scope_1208'] deliveries=4<br>1 allocation(s) totalling $130; 0 comparison(s); 11 cited source(s) |
| case_281 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_469', 'scope_470'] deliveries=3<br>1 allocation(s) totalling $62; 1 comparison(s); 13 cited source(s) |
| case_282 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_471', 'scope_472'] deliveries=3<br>1 allocation(s) totalling $150; 0 comparison(s); 13 cited source(s) |
| case_283 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1210', 'scope_1211'] deliveries=3<br>1 allocation(s) totalling $160; 1 comparison(s); 11 cited source(s) |
| case_285 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1212', 'scope_1213', 'scope_1214'] deliveries=4<br>1 allocation(s) totalling $155; 0 comparison(s); 11 cited source(s) |
| case_287 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1215', 'scope_1216', 'scope_1217', 'scope_1218'] deliveries=4<br>1 allocation(s) totalling $150; 0 comparison(s); 12 cited source(s) |
| case_288 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1219', 'scope_1220', 'scope_1221'] deliveries=4<br>1 allocation(s) totalling $145; 0 comparison(s); 11 cited source(s) |
| case_289 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_821', 'scope_822', 'scope_823'] deliveries=6<br>1 allocation(s) totalling $125; 0 comparison(s); 17 cited source(s) |
| case_290 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_824', 'scope_825'] deliveries=2<br>1 allocation(s) totalling $80; 0 comparison(s); 10 cited source(s) |
| case_291 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_475', 'scope_476'] deliveries=3<br>1 allocation(s) totalling $160; 0 comparison(s); 12 cited source(s) |
| case_293 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_291', 'scope_292'] deliveries=3<br>2 allocation(s) totalling $120; 1 comparison(s); 13 cited source(s) |
| case_294 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_150', 'scope_151'] deliveries=3<br>1 allocation(s) totalling $145; 1 comparison(s); 12 cited source(s) |
| case_295 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_828', 'scope_829', 'scope_830'] deliveries=6<br>1 allocation(s) totalling $120; 0 comparison(s); 17 cited source(s) |
| case_296 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1402'] deliveries=2<br>1 allocation(s) totalling $155; 0 comparison(s); 7 cited source(s) |
| case_297 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_831', 'scope_832', 'scope_833'] deliveries=6<br>1 allocation(s) totalling $160; 0 comparison(s); 17 cited source(s) |
| case_298 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_477'] deliveries=2<br>1 allocation(s) totalling $75; 0 comparison(s); 8 cited source(s) |
| case_299 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_478', 'scope_479'] deliveries=3<br>1 allocation(s) totalling $125; 1 comparison(s); 11 cited source(s) |
| case_300 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1223', 'scope_1224'] deliveries=3<br>1 allocation(s) totalling $140; 1 comparison(s); 11 cited source(s) |
| case_302 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_229', 'scope_230'] deliveries=3<br>1 allocation(s) totalling $150; 1 comparison(s); 12 cited source(s) |
| case_303 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1225', 'scope_1226'] deliveries=3<br>1 allocation(s) totalling $150; 0 comparison(s); 12 cited source(s) |
| case_304 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1227', 'scope_1228'] deliveries=3<br>1 allocation(s) totalling $155; 0 comparison(s); 11 cited source(s) |
| case_305 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1229', 'scope_1230'] deliveries=3<br>1 allocation(s) totalling $120; 2 comparison(s); 14 cited source(s) |
| case_306 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1231', 'scope_1232', 'scope_1233'] deliveries=4<br>1 allocation(s) totalling $140; 0 comparison(s); 11 cited source(s) |
| case_307 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_480', 'scope_481'] deliveries=3<br>1 allocation(s) totalling $75; 0 comparison(s); 12 cited source(s) |
| case_308 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_482', 'scope_483'] deliveries=3<br>1 allocation(s) totalling $55; 0 comparison(s); 12 cited source(s) |
| case_309 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_484', 'scope_485'] deliveries=3<br>1 allocation(s) totalling $155; 0 comparison(s); 11 cited source(s) |
| case_311 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_486'] deliveries=2<br>1 allocation(s) totalling $60; 0 comparison(s); 8 cited source(s) |
| case_312 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_838', 'scope_839'] deliveries=2<br>1 allocation(s) totalling $145; 0 comparison(s); 10 cited source(s) |
| case_313 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1403', 'scope_1404'] deliveries=3<br>2 allocation(s) totalling $160; 1 comparison(s); 14 cited source(s) |
| case_314 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1234', 'scope_1235', 'scope_1236'] deliveries=4<br>1 allocation(s) totalling $130; 0 comparison(s); 11 cited source(s) |
| case_315 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_487'] deliveries=2<br>1 allocation(s) totalling $150; 0 comparison(s); 9 cited source(s) |
| case_316 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_840', 'scope_841', 'scope_842', 'scope_843'] deliveries=4<br>1 allocation(s) totalling $140; 0 comparison(s); 14 cited source(s) |
| case_317 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_148', 'scope_149'] deliveries=3<br>1 allocation(s) totalling $145; 1 comparison(s); 12 cited source(s) |
| case_318 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_156', 'scope_157'] deliveries=3<br>1 allocation(s) totalling $155; 1 comparison(s); 12 cited source(s) |
| case_319 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1405', 'scope_1406'] deliveries=3<br>2 allocation(s) totalling $155; 1 comparison(s); 14 cited source(s) |
| case_320 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1407', 'scope_1408'] deliveries=3<br>2 allocation(s) totalling $140; 1 comparison(s); 14 cited source(s) |
| case_322 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_488', 'scope_489'] deliveries=3<br>1 allocation(s) totalling $135; 0 comparison(s); 11 cited source(s) |
| case_323 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_490', 'scope_491'] deliveries=3<br>1 allocation(s) totalling $120; 0 comparison(s); 12 cited source(s) |
| case_325 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1237', 'scope_1238', 'scope_1239'] deliveries=4<br>1 allocation(s) totalling $120; 0 comparison(s); 11 cited source(s) |
| case_326 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1240', 'scope_1241'] deliveries=3<br>1 allocation(s) totalling $135; 0 comparison(s); 11 cited source(s) |
| case_327 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_492'] deliveries=2<br>1 allocation(s) totalling $60; 0 comparison(s); 8 cited source(s) |
| case_328 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1409', 'scope_1410'] deliveries=3<br>2 allocation(s) totalling $150; 1 comparison(s); 14 cited source(s) |
| case_329 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_493', 'scope_494', 'scope_495'] deliveries=3<br>1 allocation(s) totalling $150; 0 comparison(s); 11 cited source(s) |
| case_330 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_848', 'scope_849'] deliveries=3<br>2 allocation(s) totalling $102; 0 comparison(s); 14 cited source(s) |
| case_331 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1243', 'scope_1244'] deliveries=3<br>1 allocation(s) totalling $120; 1 comparison(s); 11 cited source(s) |
| case_332 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1411', 'scope_1412'] deliveries=2<br>2 allocation(s) totalling $120; 1 comparison(s); 12 cited source(s) |
| case_333 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1413', 'scope_1414'] deliveries=2<br>2 allocation(s) totalling $150; 1 comparison(s); 12 cited source(s) |
| case_334 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_850', 'scope_851'] deliveries=3<br>2 allocation(s) totalling $102; 0 comparison(s); 13 cited source(s) |
| case_335 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_852', 'scope_853'] deliveries=2<br>1 allocation(s) totalling $75; 0 comparison(s); 10 cited source(s) |
| case_336 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1245', 'scope_1246', 'scope_1247'] deliveries=4<br>1 allocation(s) totalling $140; 0 comparison(s); 11 cited source(s) |
| case_337 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_144', 'scope_145'] deliveries=3<br>1 allocation(s) totalling $140; 1 comparison(s); 12 cited source(s) |
| case_339 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_498', 'scope_499'] deliveries=3<br>1 allocation(s) totalling $125; 0 comparison(s); 10 cited source(s) |
| case_340 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_854', 'scope_855', 'scope_856'] deliveries=6<br>1 allocation(s) totalling $145; 0 comparison(s); 17 cited source(s) |
| case_342 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_859', 'scope_860', 'scope_861'] deliveries=6<br>1 allocation(s) totalling $135; 0 comparison(s); 17 cited source(s) |
| case_343 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_500', 'scope_501'] deliveries=3<br>1 allocation(s) totalling $160; 0 comparison(s); 12 cited source(s) |
| case_346 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_504', 'scope_505'] deliveries=3<br>1 allocation(s) totalling $125; 0 comparison(s); 12 cited source(s) |
| case_347 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_158', 'scope_159'] deliveries=3<br>1 allocation(s) totalling $155; 1 comparison(s); 12 cited source(s) |
| case_348 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_506'] deliveries=2<br>1 allocation(s) totalling $150; 0 comparison(s); 9 cited source(s) |
| case_349 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_507', 'scope_508'] deliveries=3<br>1 allocation(s) totalling $140; 0 comparison(s); 9 cited source(s) |
| case_350 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1248', 'scope_1249', 'scope_1250'] deliveries=4<br>1 allocation(s) totalling $160; 0 comparison(s); 11 cited source(s) |
| case_351 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_864', 'scope_865', 'scope_866'] deliveries=6<br>1 allocation(s) totalling $155; 0 comparison(s); 17 cited source(s) |
| case_352 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_299', 'scope_300'] deliveries=3<br>2 allocation(s) totalling $144; 1 comparison(s); 11 cited source(s) |
| case_353 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_867', 'scope_868'] deliveries=3<br>2 allocation(s) totalling $105; 1 comparison(s); 14 cited source(s) |
| case_354 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1251', 'scope_1252', 'scope_1253'] deliveries=4<br>1 allocation(s) totalling $130; 0 comparison(s); 11 cited source(s) |
| case_355 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_248', 'scope_249'] deliveries=4<br>1 allocation(s) totalling $130; 2 comparison(s); 14 cited source(s) |
| case_358 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_509', 'scope_510'] deliveries=3<br>1 allocation(s) totalling $130; 0 comparison(s); 10 cited source(s) |
| case_359 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1255', 'scope_1256'] deliveries=3<br>1 allocation(s) totalling $150; 1 comparison(s); 11 cited source(s) |
| case_360 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_511', 'scope_512'] deliveries=3<br>1 allocation(s) totalling $145; 0 comparison(s); 11 cited source(s) |
| case_361 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_513', 'scope_514'] deliveries=3<br>1 allocation(s) totalling $120; 0 comparison(s); 11 cited source(s) |
| case_362 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_874', 'scope_875', 'scope_876'] deliveries=6<br>1 allocation(s) totalling $155; 0 comparison(s); 17 cited source(s) |
| case_364 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1257', 'scope_1258', 'scope_1259'] deliveries=4<br>1 allocation(s) totalling $155; 0 comparison(s); 11 cited source(s) |
| case_365 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_877', 'scope_878'] deliveries=2<br>1 allocation(s) totalling $160; 0 comparison(s); 10 cited source(s) |
| case_366 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_517', 'scope_518'] deliveries=3<br>1 allocation(s) totalling $72; 1 comparison(s); 12 cited source(s) |
| case_367 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_879', 'scope_880'] deliveries=2<br>1 allocation(s) totalling $65; 0 comparison(s); 10 cited source(s) |
| case_370 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_883', 'scope_884'] deliveries=2<br>1 allocation(s) totalling $80; 0 comparison(s); 10 cited source(s) |
| case_371 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1261', 'scope_1262'] deliveries=3<br>1 allocation(s) totalling $155; 1 comparison(s); 11 cited source(s) |
| case_372 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_885', 'scope_886', 'scope_887'] deliveries=6<br>1 allocation(s) totalling $150; 0 comparison(s); 17 cited source(s) |
| case_374 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_305', 'scope_306'] deliveries=3<br>2 allocation(s) totalling $170; 1 comparison(s); 11 cited source(s) |
| case_375 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1415', 'scope_1416'] deliveries=2<br>2 allocation(s) totalling $145; 1 comparison(s); 12 cited source(s) |
| case_376 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1263', 'scope_1264'] deliveries=3<br>1 allocation(s) totalling $140; 2 comparison(s); 15 cited source(s) |
| case_377 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1266', 'scope_1267'] deliveries=3<br>1 allocation(s) totalling $130; 1 comparison(s); 11 cited source(s) |
| case_378 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_215', 'scope_216'] deliveries=3<br>1 allocation(s) totalling $135; 1 comparison(s); 12 cited source(s) |
| case_379 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1268', 'scope_1269'] deliveries=3<br>1 allocation(s) totalling $125; 2 comparison(s); 15 cited source(s) |
| case_380 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_521', 'scope_522'] deliveries=3<br>1 allocation(s) totalling $135; 0 comparison(s); 10 cited source(s) |
| case_382 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_525', 'scope_526'] deliveries=3<br>1 allocation(s) totalling $140; 1 comparison(s); 9 cited source(s) |
| case_383 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1417', 'scope_1418'] deliveries=2<br>2 allocation(s) totalling $120; 1 comparison(s); 12 cited source(s) |
| case_384 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1271', 'scope_1272'] deliveries=3<br>1 allocation(s) totalling $125; 1 comparison(s); 11 cited source(s) |
| case_385 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_890', 'scope_891'] deliveries=2<br>1 allocation(s) totalling $65; 0 comparison(s); 10 cited source(s) |
| case_386 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1419', 'scope_1420'] deliveries=2<br>2 allocation(s) totalling $140; 1 comparison(s); 12 cited source(s) |
| case_387 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_892', 'scope_893', 'scope_894'] deliveries=6<br>1 allocation(s) totalling $160; 0 comparison(s); 17 cited source(s) |
| case_388 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1273', 'scope_1274'] deliveries=3<br>1 allocation(s) totalling $120; 2 comparison(s); 14 cited source(s) |
| case_389 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_527', 'scope_528'] deliveries=3<br>1 allocation(s) totalling $130; 0 comparison(s); 9 cited source(s) |
| case_390 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_529'] deliveries=2<br>1 allocation(s) totalling $75; 0 comparison(s); 8 cited source(s) |
| case_391 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1275', 'scope_1276'] deliveries=3<br>1 allocation(s) totalling $160; 2 comparison(s); 15 cited source(s) |
| case_392 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1421', 'scope_1422'] deliveries=2<br>2 allocation(s) totalling $140; 1 comparison(s); 12 cited source(s) |
| case_393 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_129', 'scope_130'] deliveries=3<br>1 allocation(s) totalling $120; 1 comparison(s); 12 cited source(s) |
| case_394 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_895', 'scope_896', 'scope_897'] deliveries=6<br>1 allocation(s) totalling $130; 2 comparison(s); 22 cited source(s) |
| case_395 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_530', 'scope_531'] deliveries=3<br>1 allocation(s) totalling $120; 0 comparison(s); 11 cited source(s) |
| case_396 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_898', 'scope_899'] deliveries=3<br>2 allocation(s) totalling $95; 0 comparison(s); 14 cited source(s) |
| case_397 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1277', 'scope_1278'] deliveries=3<br>1 allocation(s) totalling $160; 2 comparison(s); 15 cited source(s) |
| case_398 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_900', 'scope_901'] deliveries=2<br>1 allocation(s) totalling $125; 0 comparison(s); 10 cited source(s) |
| case_399 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_233', 'scope_234'] deliveries=3<br>1 allocation(s) totalling $155; 1 comparison(s); 12 cited source(s) |
| case_400 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_902', 'scope_903'] deliveries=2<br>1 allocation(s) totalling $120; 0 comparison(s); 10 cited source(s) |
| case_401 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1423', 'scope_1424'] deliveries=2<br>2 allocation(s) totalling $120; 1 comparison(s); 12 cited source(s) |
| case_402 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1425', 'scope_1426'] deliveries=3<br>2 allocation(s) totalling $135; 1 comparison(s); 14 cited source(s) |
| case_404 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1427', 'scope_1428'] deliveries=3<br>2 allocation(s) totalling $145; 1 comparison(s); 14 cited source(s) |
| case_406 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_534', 'scope_535'] deliveries=3<br>1 allocation(s) totalling $72; 1 comparison(s); 12 cited source(s) |
| case_407 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1279', 'scope_1280'] deliveries=3<br>1 allocation(s) totalling $125; 0 comparison(s); 11 cited source(s) |
| case_408 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_536', 'scope_537'] deliveries=3<br>1 allocation(s) totalling $145; 0 comparison(s); 11 cited source(s) |
| case_409 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1281', 'scope_1282'] deliveries=3<br>1 allocation(s) totalling $120; 2 comparison(s); 14 cited source(s) |
| case_411 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_202', 'scope_203'] deliveries=3<br>1 allocation(s) totalling $120; 1 comparison(s); 12 cited source(s) |
| case_412 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_135', 'scope_136'] deliveries=4<br>1 allocation(s) totalling $130; 2 comparison(s); 14 cited source(s) |
| case_413 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1283', 'scope_1284', 'scope_1285'] deliveries=4<br>1 allocation(s) totalling $160; 0 comparison(s); 11 cited source(s) |
| case_414 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_321', 'scope_322'] deliveries=3<br>2 allocation(s) totalling $143; 1 comparison(s); 11 cited source(s) |
| case_415 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_185', 'scope_186'] deliveries=3<br>1 allocation(s) totalling $145; 1 comparison(s); 12 cited source(s) |
| case_416 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1429', 'scope_1430'] deliveries=2<br>2 allocation(s) totalling $140; 1 comparison(s); 12 cited source(s) |
| case_417 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_540', 'scope_541'] deliveries=3<br>1 allocation(s) totalling $140; 0 comparison(s); 11 cited source(s) |
| case_418 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_542', 'scope_543'] deliveries=2<br>1 allocation(s) totalling $150; 0 comparison(s); 10 cited source(s) |
| case_419 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_906', 'scope_907'] deliveries=3<br>2 allocation(s) totalling $95; 0 comparison(s); 14 cited source(s) |
| case_421 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_546'] deliveries=2<br>1 allocation(s) totalling $140; 0 comparison(s); 9 cited source(s) |
| case_422 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_547'] deliveries=2<br>1 allocation(s) totalling $120; 0 comparison(s); 9 cited source(s) |
| case_423 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_908', 'scope_909'] deliveries=2<br>1 allocation(s) totalling $70; 0 comparison(s); 10 cited source(s) |
| case_424 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_165', 'scope_166'] deliveries=3<br>1 allocation(s) totalling $120; 1 comparison(s); 12 cited source(s) |
| case_425 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1286', 'scope_1287', 'scope_1288'] deliveries=4<br>1 allocation(s) totalling $130; 0 comparison(s); 11 cited source(s) |
| case_426 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_297', 'scope_298'] deliveries=3<br>2 allocation(s) totalling $135; 0 comparison(s); 13 cited source(s) |
| case_427 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_244', 'scope_245'] deliveries=3<br>1 allocation(s) totalling $125; 1 comparison(s); 12 cited source(s) |
| case_429 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_548', 'scope_549'] deliveries=3<br>0 allocation(s) totalling $0; 1 comparison(s); 9 cited source(s) |
| case_430 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_913', 'scope_914'] deliveries=3<br>2 allocation(s) totalling $107; 0 comparison(s); 14 cited source(s) |
| case_431 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_550', 'scope_551'] deliveries=3<br>1 allocation(s) totalling $140; 0 comparison(s); 9 cited source(s) |
| case_432 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_552', 'scope_553'] deliveries=3<br>1 allocation(s) totalling $67; 1 comparison(s); 12 cited source(s) |
| case_433 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_253', 'scope_254', 'scope_255', 'scope_256'] deliveries=4<br>1 allocation(s) totalling $110; 1 comparison(s); 14 cited source(s) |
| case_434 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_915', 'scope_916', 'scope_917', 'scope_918'] deliveries=4<br>1 allocation(s) totalling $140; 0 comparison(s); 14 cited source(s) |
| case_435 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1289', 'scope_1290'] deliveries=3<br>1 allocation(s) totalling $160; 2 comparison(s); 15 cited source(s) |
| case_436 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_919', 'scope_920'] deliveries=2<br>1 allocation(s) totalling $72; 0 comparison(s); 10 cited source(s) |
| case_437 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_237', 'scope_238'] deliveries=3<br>1 allocation(s) totalling $160; 1 comparison(s); 12 cited source(s) |
| case_438 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_179', 'scope_180'] deliveries=3<br>1 allocation(s) totalling $135; 1 comparison(s); 12 cited source(s) |
| case_440 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_556', 'scope_557'] deliveries=3<br>1 allocation(s) totalling $65; 0 comparison(s); 12 cited source(s) |
| case_441 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_921', 'scope_922'] deliveries=3<br>2 allocation(s) totalling $95; 0 comparison(s); 13 cited source(s) |
| case_442 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_293', 'scope_294'] deliveries=3<br>2 allocation(s) totalling $120; 1 comparison(s); 13 cited source(s) |
| case_443 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_923', 'scope_924'] deliveries=2<br>1 allocation(s) totalling $140; 0 comparison(s); 10 cited source(s) |
| case_444 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_925', 'scope_926'] deliveries=3<br>2 allocation(s) totalling $95; 0 comparison(s); 14 cited source(s) |
| case_446 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_323', 'scope_324'] deliveries=3<br>2 allocation(s) totalling $122; 1 comparison(s); 11 cited source(s) |
| case_447 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_929', 'scope_930', 'scope_931'] deliveries=6<br>1 allocation(s) totalling $120; 0 comparison(s); 17 cited source(s) |
| case_448 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1291', 'scope_1292', 'scope_1293'] deliveries=4<br>1 allocation(s) totalling $130; 0 comparison(s); 11 cited source(s) |
| case_449 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_206', 'scope_207'] deliveries=4<br>1 allocation(s) totalling $125; 2 comparison(s); 14 cited source(s) |
| case_450 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_932', 'scope_933', 'scope_934'] deliveries=6<br>1 allocation(s) totalling $160; 0 comparison(s); 17 cited source(s) |
| case_451 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1294', 'scope_1295'] deliveries=3<br>1 allocation(s) totalling $125; 0 comparison(s); 11 cited source(s) |
| case_452 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1296', 'scope_1297', 'scope_1298'] deliveries=3<br>1 allocation(s) totalling $150; 0 comparison(s); 12 cited source(s) |
| case_453 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_558', 'scope_559'] deliveries=3<br>1 allocation(s) totalling $130; 0 comparison(s); 11 cited source(s) |
| case_454 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1299', 'scope_1300'] deliveries=3<br>1 allocation(s) totalling $155; 2 comparison(s); 14 cited source(s) |
| case_455 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1301', 'scope_1302'] deliveries=3<br>1 allocation(s) totalling $120; 2 comparison(s); 14 cited source(s) |
| case_456 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1303', 'scope_1304'] deliveries=3<br>1 allocation(s) totalling $160; 2 comparison(s); 15 cited source(s) |
| case_457 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_189', 'scope_190'] deliveries=4<br>1 allocation(s) totalling $150; 1 comparison(s); 16 cited source(s) |
| case_458 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_169', 'scope_170'] deliveries=3<br>1 allocation(s) totalling $125; 1 comparison(s); 12 cited source(s) |
| case_459 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1305', 'scope_1306', 'scope_1307'] deliveries=4<br>1 allocation(s) totalling $110; 1 comparison(s); 13 cited source(s) |
| case_460 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_935', 'scope_936', 'scope_937'] deliveries=6<br>1 allocation(s) totalling $155; 0 comparison(s); 17 cited source(s) |
| case_461 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_560', 'scope_561'] deliveries=3<br>1 allocation(s) totalling $130; 0 comparison(s); 11 cited source(s) |
| case_462 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_938', 'scope_939'] deliveries=2<br>1 allocation(s) totalling $62; 0 comparison(s); 10 cited source(s) |
| case_463 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_940', 'scope_941'] deliveries=3<br>2 allocation(s) totalling $97; 0 comparison(s); 14 cited source(s) |
| case_464 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_942', 'scope_943', 'scope_944'] deliveries=6<br>1 allocation(s) totalling $125; 0 comparison(s); 17 cited source(s) |
| case_465 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1431', 'scope_1432'] deliveries=3<br>2 allocation(s) totalling $145; 1 comparison(s); 14 cited source(s) |
| case_466 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_562', 'scope_563'] deliveries=3<br>1 allocation(s) totalling $125; 0 comparison(s); 11 cited source(s) |
| case_467 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_945', 'scope_946'] deliveries=2<br>1 allocation(s) totalling $130; 0 comparison(s); 10 cited source(s) |
| case_468 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_947', 'scope_948'] deliveries=2<br>1 allocation(s) totalling $155; 0 comparison(s); 10 cited source(s) |
| case_469 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1308', 'scope_1309', 'scope_1310'] deliveries=4<br>1 allocation(s) totalling $155; 0 comparison(s); 11 cited source(s) |
| case_470 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_564', 'scope_565'] deliveries=3<br>1 allocation(s) totalling $135; 0 comparison(s); 12 cited source(s) |
| case_471 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_152', 'scope_153'] deliveries=3<br>1 allocation(s) totalling $150; 1 comparison(s); 12 cited source(s) |
| case_472 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_949', 'scope_950'] deliveries=3<br>2 allocation(s) totalling $97; 0 comparison(s); 13 cited source(s) |
| case_473 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_951', 'scope_952'] deliveries=2<br>1 allocation(s) totalling $77; 0 comparison(s); 10 cited source(s) |
| case_474 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_231', 'scope_232'] deliveries=3<br>1 allocation(s) totalling $155; 1 comparison(s); 12 cited source(s) |
| case_477 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_568', 'scope_569'] deliveries=3<br>1 allocation(s) totalling $57; 0 comparison(s); 12 cited source(s) |
| case_479 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_227', 'scope_228'] deliveries=3<br>1 allocation(s) totalling $150; 1 comparison(s); 12 cited source(s) |
| case_480 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_955', 'scope_956'] deliveries=2<br>1 allocation(s) totalling $135; 0 comparison(s); 10 cited source(s) |
| case_481 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_572', 'scope_573'] deliveries=3<br>1 allocation(s) totalling $140; 1 comparison(s); 11 cited source(s) |
| case_482 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_574', 'scope_575'] deliveries=3<br>1 allocation(s) totalling $67; 1 comparison(s); 13 cited source(s) |
| case_483 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1311', 'scope_1312', 'scope_1313'] deliveries=4<br>1 allocation(s) totalling $145; 0 comparison(s); 11 cited source(s) |
| case_484 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_957', 'scope_958', 'scope_959', 'scope_960'] deliveries=4<br>1 allocation(s) totalling $140; 0 comparison(s); 14 cited source(s) |
| case_485 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1314', 'scope_1315', 'scope_1316'] deliveries=4<br>1 allocation(s) totalling $120; 0 comparison(s); 11 cited source(s) |
| case_486 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_183', 'scope_184'] deliveries=3<br>1 allocation(s) totalling $140; 1 comparison(s); 12 cited source(s) |
| case_487 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_576'] deliveries=2<br>1 allocation(s) totalling $60; 0 comparison(s); 8 cited source(s) |
| case_488 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_961', 'scope_962'] deliveries=2<br>1 allocation(s) totalling $155; 1 comparison(s); 10 cited source(s) |
| case_490 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_317', 'scope_318'] deliveries=3<br>2 allocation(s) totalling $163; 1 comparison(s); 11 cited source(s) |
| case_491 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_963', 'scope_964', 'scope_965'] deliveries=6<br>1 allocation(s) totalling $120; 0 comparison(s); 17 cited source(s) |
| case_492 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_966', 'scope_967'] deliveries=2<br>1 allocation(s) totalling $77; 0 comparison(s); 10 cited source(s) |
| case_494 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1318', 'scope_1319'] deliveries=3<br>1 allocation(s) totalling $125; 1 comparison(s); 11 cited source(s) |
| case_495 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1433', 'scope_1434'] deliveries=2<br>2 allocation(s) totalling $120; 1 comparison(s); 12 cited source(s) |
| case_497 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_581', 'scope_582'] deliveries=3<br>1 allocation(s) totalling $145; 0 comparison(s); 11 cited source(s) |
| case_498 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_583'] deliveries=2<br>1 allocation(s) totalling $72; 0 comparison(s); 8 cited source(s) |
| case_499 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_970', 'scope_971'] deliveries=2<br>1 allocation(s) totalling $160; 0 comparison(s); 10 cited source(s) |
| case_500 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1435', 'scope_1436'] deliveries=2<br>2 allocation(s) totalling $130; 1 comparison(s); 12 cited source(s) |
| case_501 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_181', 'scope_182'] deliveries=3<br>1 allocation(s) totalling $140; 1 comparison(s); 12 cited source(s) |
| case_502 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1320', 'scope_1321', 'scope_1322'] deliveries=4<br>1 allocation(s) totalling $120; 0 comparison(s); 11 cited source(s) |
| case_503 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_246', 'scope_247'] deliveries=3<br>1 allocation(s) totalling $125; 1 comparison(s); 12 cited source(s) |
| case_505 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_975', 'scope_976'] deliveries=3<br>2 allocation(s) totalling $110; 0 comparison(s); 14 cited source(s) |
| case_507 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_586', 'scope_587'] deliveries=3<br>1 allocation(s) totalling $155; 0 comparison(s); 11 cited source(s) |
| case_510 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_590', 'scope_591'] deliveries=3<br>1 allocation(s) totalling $120; 0 comparison(s); 11 cited source(s) |
| case_512 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_980', 'scope_981'] deliveries=3<br>2 allocation(s) totalling $97; 0 comparison(s); 13 cited source(s) |
| case_513 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1323', 'scope_1324'] deliveries=3<br>1 allocation(s) totalling $135; 0 comparison(s); 13 cited source(s) |
| case_514 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_982', 'scope_983'] deliveries=2<br>1 allocation(s) totalling $62; 0 comparison(s); 10 cited source(s) |
| case_515 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1437', 'scope_1438'] deliveries=2<br>2 allocation(s) totalling $150; 1 comparison(s); 12 cited source(s) |
| case_516 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1325', 'scope_1326'] deliveries=3<br>1 allocation(s) totalling $125; 0 comparison(s); 11 cited source(s) |
| case_517 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1327', 'scope_1328', 'scope_1329'] deliveries=4<br>1 allocation(s) totalling $150; 0 comparison(s); 11 cited source(s) |
| case_518 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_594', 'scope_595'] deliveries=3<br>1 allocation(s) totalling $160; 0 comparison(s); 13 cited source(s) |
| case_519 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_984', 'scope_985', 'scope_986', 'scope_987'] deliveries=4<br>1 allocation(s) totalling $140; 0 comparison(s); 14 cited source(s) |
| case_520 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_596', 'scope_597'] deliveries=3<br>1 allocation(s) totalling $60; 0 comparison(s); 12 cited source(s) |
| case_521 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_598', 'scope_599'] deliveries=3<br>1 allocation(s) totalling $155; 1 comparison(s); 11 cited source(s) |
| case_522 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_600'] deliveries=2<br>1 allocation(s) totalling $62; 0 comparison(s); 8 cited source(s) |
| case_523 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1439', 'scope_1440'] deliveries=2<br>2 allocation(s) totalling $120; 1 comparison(s); 12 cited source(s) |
| case_525 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_601', 'scope_602'] deliveries=3<br>1 allocation(s) totalling $70; 1 comparison(s); 12 cited source(s) |
| case_526 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_990', 'scope_991'] deliveries=3<br>2 allocation(s) totalling $100; 0 comparison(s); 14 cited source(s) |
| case_528 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_211', 'scope_212'] deliveries=3<br>1 allocation(s) totalling $130; 1 comparison(s); 12 cited source(s) |
| case_529 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_994', 'scope_995'] deliveries=3<br>2 allocation(s) totalling $97; 0 comparison(s); 13 cited source(s) |
| case_531 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_219', 'scope_220'] deliveries=3<br>1 allocation(s) totalling $140; 2 comparison(s); 12 cited source(s) |
| case_532 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1441'] deliveries=2<br>1 allocation(s) totalling $125; 0 comparison(s); 7 cited source(s) |
| case_533 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1442', 'scope_1443'] deliveries=3<br>2 allocation(s) totalling $150; 1 comparison(s); 14 cited source(s) |
| case_534 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1330', 'scope_1331', 'scope_1332'] deliveries=4<br>1 allocation(s) totalling $120; 0 comparison(s); 11 cited source(s) |
| case_535 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_605'] deliveries=2<br>1 allocation(s) totalling $140; 0 comparison(s); 9 cited source(s) |
| case_536 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1333', 'scope_1334'] deliveries=3<br>1 allocation(s) totalling $140; 2 comparison(s); 15 cited source(s) |
| case_537 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_996', 'scope_997'] deliveries=3<br>2 allocation(s) totalling $100; 0 comparison(s); 13 cited source(s) |
| case_538 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_998', 'scope_999', 'scope_1000'] deliveries=6<br>1 allocation(s) totalling $135; 0 comparison(s); 17 cited source(s) |
| case_539 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_127', 'scope_128'] deliveries=3<br>1 allocation(s) totalling $120; 1 comparison(s); 12 cited source(s) |
| case_541 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_250', 'scope_251', 'scope_252'] deliveries=4<br>1 allocation(s) totalling $130; 2 comparison(s); 15 cited source(s) |
| case_542 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_606', 'scope_607'] deliveries=3<br>1 allocation(s) totalling $140; 1 comparison(s); 11 cited source(s) |
| case_543 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1003', 'scope_1004', 'scope_1005'] deliveries=6<br>1 allocation(s) totalling $120; 0 comparison(s); 17 cited source(s) |
| case_544 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1006', 'scope_1007'] deliveries=2<br>1 allocation(s) totalling $150; 0 comparison(s); 10 cited source(s) |
| case_545 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_608'] deliveries=2<br>1 allocation(s) totalling $65; 0 comparison(s); 8 cited source(s) |
| case_546 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1008', 'scope_1009'] deliveries=3<br>2 allocation(s) totalling $107; 0 comparison(s); 13 cited source(s) |
| case_547 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1010', 'scope_1011', 'scope_1012'] deliveries=6<br>1 allocation(s) totalling $155; 0 comparison(s); 17 cited source(s) |
| case_548 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_609', 'scope_610'] deliveries=3<br>1 allocation(s) totalling $145; 0 comparison(s); 10 cited source(s) |
| case_550 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_131', 'scope_132'] deliveries=3<br>1 allocation(s) totalling $125; 1 comparison(s); 12 cited source(s) |
| case_551 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_613', 'scope_614'] deliveries=3<br>1 allocation(s) totalling $125; 1 comparison(s); 11 cited source(s) |
| case_552 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1013', 'scope_1014'] deliveries=3<br>2 allocation(s) totalling $105; 0 comparison(s); 14 cited source(s) |
| case_553 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_615', 'scope_616'] deliveries=3<br>1 allocation(s) totalling $130; 0 comparison(s); 11 cited source(s) |
| case_554 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_617', 'scope_618'] deliveries=3<br>1 allocation(s) totalling $145; 0 comparison(s); 10 cited source(s) |
| case_555 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_619'] deliveries=2<br>1 allocation(s) totalling $70; 0 comparison(s); 8 cited source(s) |
| case_556 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1015', 'scope_1016'] deliveries=3<br>2 allocation(s) totalling $107; 0 comparison(s); 14 cited source(s) |
| case_557 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1017', 'scope_1018'] deliveries=2<br>1 allocation(s) totalling $62; 0 comparison(s); 10 cited source(s) |
| case_559 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_622'] deliveries=2<br>1 allocation(s) totalling $62; 0 comparison(s); 8 cited source(s) |
| case_561 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_187', 'scope_188'] deliveries=3<br>1 allocation(s) totalling $145; 1 comparison(s); 12 cited source(s) |
| case_562 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_623', 'scope_624'] deliveries=3<br>1 allocation(s) totalling $130; 0 comparison(s); 11 cited source(s) |
| case_565 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_239', 'scope_240'] deliveries=4<br>1 allocation(s) totalling $120; 2 comparison(s); 14 cited source(s) |
| case_567 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1025', 'scope_1026'] deliveries=2<br>1 allocation(s) totalling $155; 0 comparison(s); 10 cited source(s) |
| case_568 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_627'] deliveries=2<br>1 allocation(s) totalling $125; 0 comparison(s); 9 cited source(s) |
| case_569 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1444'] deliveries=2<br>1 allocation(s) totalling $125; 0 comparison(s); 7 cited source(s) |
| case_570 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1335', 'scope_1336'] deliveries=3<br>1 allocation(s) totalling $130; 1 comparison(s); 13 cited source(s) |
| case_571 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_628', 'scope_629'] deliveries=3<br>1 allocation(s) totalling $67; 1 comparison(s); 13 cited source(s) |
| case_572 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1337', 'scope_1338'] deliveries=3<br>1 allocation(s) totalling $120; 0 comparison(s); 11 cited source(s) |
| case_573 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1339', 'scope_1340', 'scope_1341'] deliveries=4<br>1 allocation(s) totalling $145; 0 comparison(s); 11 cited source(s) |
| case_574 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1027', 'scope_1028'] deliveries=2<br>1 allocation(s) totalling $150; 0 comparison(s); 10 cited source(s) |
| case_575 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1029', 'scope_1030'] deliveries=3<br>2 allocation(s) totalling $110; 0 comparison(s); 13 cited source(s) |
| case_576 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1031', 'scope_1032'] deliveries=2<br>1 allocation(s) totalling $67; 0 comparison(s); 10 cited source(s) |
| case_577 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_630', 'scope_631'] deliveries=3<br>1 allocation(s) totalling $125; 0 comparison(s); 11 cited source(s) |
| case_578 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_632', 'scope_633'] deliveries=3<br>1 allocation(s) totalling $70; 1 comparison(s); 13 cited source(s) |
| case_579 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1342', 'scope_1343'] deliveries=3<br>1 allocation(s) totalling $140; 2 comparison(s); 14 cited source(s) |
| case_580 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_634', 'scope_635'] deliveries=3<br>1 allocation(s) totalling $160; 0 comparison(s); 11 cited source(s) |
| case_581 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1344', 'scope_1345'] deliveries=3<br>1 allocation(s) totalling $145; 0 comparison(s); 11 cited source(s) |
| case_582 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1346', 'scope_1347', 'scope_1348', 'scope_1349'] deliveries=4<br>1 allocation(s) totalling $150; 0 comparison(s); 12 cited source(s) |
| case_584 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1033', 'scope_1034'] deliveries=3<br>2 allocation(s) totalling $115; 0 comparison(s); 13 cited source(s) |
| case_585 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1035', 'scope_1036'] deliveries=3<br>2 allocation(s) totalling $110; 0 comparison(s); 13 cited source(s) |
| case_586 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_638', 'scope_639'] deliveries=3<br>1 allocation(s) totalling $73; 1 comparison(s); 12 cited source(s) |
| case_587 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1350', 'scope_1351', 'scope_1352'] deliveries=4<br>1 allocation(s) totalling $135; 0 comparison(s); 11 cited source(s) |
| case_588 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1353', 'scope_1354'] deliveries=3<br>1 allocation(s) totalling $125; 2 comparison(s); 14 cited source(s) |
| case_589 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1037', 'scope_1038'] deliveries=2<br>1 allocation(s) totalling $125; 0 comparison(s); 10 cited source(s) |
| case_590 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_640', 'scope_641'] deliveries=3<br>1 allocation(s) totalling $120; 0 comparison(s); 11 cited source(s) |
| case_591 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1039', 'scope_1040'] deliveries=3<br>2 allocation(s) totalling $112; 0 comparison(s); 13 cited source(s) |
| case_592 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_315', 'scope_316'] deliveries=3<br>2 allocation(s) totalling $147; 1 comparison(s); 11 cited source(s) |
| case_593 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1041', 'scope_1042', 'scope_1043'] deliveries=6<br>1 allocation(s) totalling $130; 0 comparison(s); 17 cited source(s) |
| case_595 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1355', 'scope_1356', 'scope_1357'] deliveries=3<br>1 allocation(s) totalling $150; 0 comparison(s); 12 cited source(s) |
| case_596 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_162', 'scope_163', 'scope_164'] deliveries=4<br>1 allocation(s) totalling $160; 2 comparison(s); 15 cited source(s) |
| case_597 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_642'] deliveries=2<br>1 allocation(s) totalling $62; 0 comparison(s); 8 cited source(s) |
| case_598 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_303', 'scope_304'] deliveries=3<br>2 allocation(s) totalling $142; 1 comparison(s); 11 cited source(s) |
| case_599 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1358', 'scope_1359'] deliveries=3<br>1 allocation(s) totalling $135; 0 comparison(s); 11 cited source(s) |
| case_600 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1445', 'scope_1446'] deliveries=3<br>2 allocation(s) totalling $130; 1 comparison(s); 14 cited source(s) |
| case_601 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1361', 'scope_1362'] deliveries=3<br>1 allocation(s) totalling $130; 1 comparison(s); 11 cited source(s) |
| case_602 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1047', 'scope_1048', 'scope_1049'] deliveries=6<br>1 allocation(s) totalling $120; 0 comparison(s); 17 cited source(s) |
| case_603 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1050', 'scope_1051', 'scope_1052'] deliveries=6<br>1 allocation(s) totalling $145; 0 comparison(s); 17 cited source(s) |
| case_604 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_643', 'scope_644', 'scope_645'] deliveries=3<br>1 allocation(s) totalling $150; 0 comparison(s); 11 cited source(s) |
| case_605 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1053', 'scope_1054'] deliveries=3<br>2 allocation(s) totalling $107; 0 comparison(s); 13 cited source(s) |
| case_606 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1363', 'scope_1364', 'scope_1365'] deliveries=4<br>1 allocation(s) totalling $125; 0 comparison(s); 11 cited source(s) |
| case_607 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1366', 'scope_1367', 'scope_1368'] deliveries=4<br>1 allocation(s) totalling $155; 0 comparison(s); 11 cited source(s) |
| case_608 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1055', 'scope_1056', 'scope_1057'] deliveries=6<br>1 allocation(s) totalling $145; 0 comparison(s); 17 cited source(s) |
| case_609 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_646'] deliveries=2<br>1 allocation(s) totalling $65; 0 comparison(s); 8 cited source(s) |
| case_610 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1369', 'scope_1370'] deliveries=3<br>1 allocation(s) totalling $155; 0 comparison(s); 11 cited source(s) |
| case_611 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1058', 'scope_1059', 'scope_1060'] deliveries=6<br>1 allocation(s) totalling $125; 0 comparison(s); 17 cited source(s) |
| case_612 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1371', 'scope_1372'] deliveries=3<br>1 allocation(s) totalling $145; 2 comparison(s); 15 cited source(s) |
| case_613 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_225', 'scope_226'] deliveries=3<br>1 allocation(s) totalling $145; 1 comparison(s); 12 cited source(s) |
| case_614 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1373', 'scope_1374'] deliveries=3<br>2 allocation(s) totalling $135; 1 comparison(s); 14 cited source(s) |
| case_617 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1066', 'scope_1067'] deliveries=2<br>1 allocation(s) totalling $125; 0 comparison(s); 10 cited source(s) |
| case_618 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1447', 'scope_1448'] deliveries=3<br>2 allocation(s) totalling $160; 1 comparison(s); 14 cited source(s) |
| case_619 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_647'] deliveries=2<br>1 allocation(s) totalling $80; 0 comparison(s); 8 cited source(s) |
| case_620 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1068', 'scope_1069'] deliveries=3<br>2 allocation(s) totalling $105; 0 comparison(s); 13 cited source(s) |
| case_621 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_648'] deliveries=2<br>1 allocation(s) totalling $120; 0 comparison(s); 9 cited source(s) |
| case_622 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1070', 'scope_1071'] deliveries=2<br>1 allocation(s) totalling $130; 0 comparison(s); 10 cited source(s) |
| case_624 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1074', 'scope_1075', 'scope_1076'] deliveries=6<br>1 allocation(s) totalling $150; 0 comparison(s); 17 cited source(s) |
| case_625 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1375', 'scope_1376'] deliveries=3<br>1 allocation(s) totalling $155; 1 comparison(s); 13 cited source(s) |
| case_626 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_649', 'scope_650'] deliveries=3<br>1 allocation(s) totalling $160; 0 comparison(s); 12 cited source(s) |
| case_627 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1377', 'scope_1378'] deliveries=3<br>1 allocation(s) totalling $130; 2 comparison(s); 15 cited source(s) |
| case_628 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1449', 'scope_1450'] deliveries=3<br>2 allocation(s) totalling $150; 1 comparison(s); 14 cited source(s) |
| case_629 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1077', 'scope_1078'] deliveries=2<br>1 allocation(s) totalling $77; 1 comparison(s); 10 cited source(s) |
| case_631 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1451', 'scope_1452'] deliveries=3<br>2 allocation(s) totalling $130; 1 comparison(s); 14 cited source(s) |
| case_632 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_194', 'scope_195'] deliveries=3<br>1 allocation(s) totalling $155; 2 comparison(s); 12 cited source(s) |
| case_634 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_653'] deliveries=2<br>1 allocation(s) totalling $155; 0 comparison(s); 9 cited source(s) |
| case_635 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_654'] deliveries=2<br>1 allocation(s) totalling $130; 0 comparison(s); 9 cited source(s) |
| case_638 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1453', 'scope_1454'] deliveries=4<br>1 allocation(s) totalling $150; 2 comparison(s); 14 cited source(s) |
| case_639 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1455', 'scope_1456', 'scope_1457'] deliveries=4<br>1 allocation(s) totalling $150; 2 comparison(s); 15 cited source(s) |
| case_640 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1458', 'scope_1459'] deliveries=3<br>1 allocation(s) totalling $120; 1 comparison(s); 11 cited source(s) |
| case_641 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1460', 'scope_1461'] deliveries=3<br>1 allocation(s) totalling $120; 1 comparison(s); 11 cited source(s) |
| case_642 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1462', 'scope_1463'] deliveries=3<br>1 allocation(s) totalling $140; 2 comparison(s); 12 cited source(s) |
| case_643 | **PASS** | ok | ok | ok | retrieved brief=yes scopes=['scope_1464', 'scope_1465'] deliveries=3<br>1 allocation(s) totalling $140; 2 comparison(s); 12 cited source(s) |
