# flakehunt

Flaky test quarantine and CI cost governor。零依赖 Python 3.10+，text/json 双出口共用同一份 Report，任何结论都带证据行。

## 为什么存在

Flakiness requires evidence of both a pass and a fail across runs. / Wasted seconds are computed from non-passing observations, giving a concrete cost.

## 三步跑通

```bash
cd flakehunt
python -m pip install -e .
python -m flakehunt --runs config/runs
python -m flakehunt --runs config/runs --format json
python -m flakehunt --runs config/runs --quarantine config/quarantine.json
```

## 输出

- text：人读报告，含每条 finding 的证据行与 note。
- json：机器消费，字段与 text 来自同一对象；`--fail-on` 控制退出码。
- 零命中时强制输出 note："未命中不等于安全"。

## 设计要点

- Flakiness requires evidence of both a pass and a fail across runs.
- Wasted seconds are computed from non-passing observations, giving a concrete cost.
- A quarantined test still appearing in CI is critical: the quarantine is not working.

## 许可

MIT
