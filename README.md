# 场序 scanord

扫描线时序控制器（行/场同步 · 消隐 · 有效像素窗）。

合取：波形仿真过 ∧ 中途清场 ∧ 肩宽装载 ∧ 综合无锁存 ∧ 双册对读 ∧ 并跑区分 ∧ 坐标对拍。

并跑为三套合装批跑：掺入坏套后，过关套名集合按裁定口径二选一——坏套连坐（batch_allred，集合为空）或坏套摘名（batch_cutbad，只摘坏套）。口径经 `POST /api/batch/rule` 切换并落盘 `data/runs/batch_rule.txt`，冷启动后不变；单套判定口径（h_back>0 且 active_pixels 非空）不随批跑改动。

```sh
docker compose up -d --build
# 观测 http://127.0.0.1:9700
# API   http://127.0.0.1:14700/api/health
```

体量：多模块 RTL、4+ 激励、20 夹具、30 策略空桩、11 页中文观测（右侧索引杂志栏，非双槽换皮）。
