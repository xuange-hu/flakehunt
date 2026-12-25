# flakehunt


[![ci](https://github.com/xuange-hu/flakehunt/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/xuange-hu/flakehunt/actions/workflows/ci.yml) [![v1](https://img.shields.io/badge/tag-v1-blue)](https://github.com/xuange-hu/flakehunt/releases/tag/v1)

Flaky test quarantine and CI cost governor。零依赖 Python 3.10+，text/json 双出口共用同一份 Report，任何结论都带证据行。

## 为什么存在

Flakiness requires evidence of both a pass and a fail across runs. / Wasted seconds are computed from non-passing observations, giving a concrete cost.

## 三步跑通

```bash
cd flakehunt
python -m pip install "flakehunt @ git+https://github.com/xuange-hu/flakehunt@v1"
python -m flakehunt --runs config/runs
python -m flakehunt --runs config/runs --format json
python -m flakehunt --runs config/runs --quarantine config/quarantine.json
```

第一条命令输出：

```text
flakehunt report
  runs        : 2
  tests       : 1
  findings    : 2
  wasted      : 3.000s
  [high    ] FH001 run-0.xml flaky test
             evidence: run-0.xml t.demo.test_a statuses=pass,fail max_time=3.000s
  [high    ] FH004 t.demo.test_a high failure rate
             evidence: t.demo.test_a statuses=pass,fail max_time=3.000s
  quarantine  : t.demo.test_a
  note: two runs are the minimum signal; more runs reduce false positives
```

## 输出

- text：人读报告，含每条 finding 的证据行与 note。
- json：机器消费，字段与 text 来自同一对象；`--fail-on` 控制 findings 退出码；解析或 I/O 错误固定退出 2。
- 零命中时强制输出 note："未命中不等于安全"。

## 设计要点

- Flakiness requires evidence of both a pass and a fail across runs.
- Wasted seconds are computed from non-passing observations, giving a concrete cost.
- A quarantined test still appearing in CI is critical: the quarantine is not working.

## 许可

MIT
