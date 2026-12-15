# 实验四：软件分析、测试与修复

应用代码位于 `lab3/code`，Android 工程仍使用 `lab3/code/android`。

```sh
cd lab3/code
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -e . -r requirements-lab4.txt
python -m pytest tests -q --cov=campus --cov-branch
python -m campus.mobile --open
```

`analyze/baseline` 是实验三提交 `31ffd94` 的 Python 快照；`analyze/seeded` 在其基础上植入 D1/D2/D3，仅用于分析和失败复现。不要启动 seeded 副本作为应用。

从仓库根目录运行：

```sh
python lab4/scripts/prepare_snapshots.py
python lab4/scripts/run_analysis.py
python lab4/test/fuzz_json.py --source lab4/analyze/baseline --output lab4/test/fuzz/before
python lab4/test/fuzz_json.py --source lab3/code --output lab4/test/fuzz/after
```

单独复现植入缺陷：将 `PYTHONPATH` 设为 `lab4/analyze/seeded` 的绝对路径，在仓库根目录运行：

```sh
python -m pytest lab3/code/tests/test_lab4_unit.py --import-mode=importlib -q
```

真/误报分类在各工具目录的 JSON 中，原始输出为 baseline.json、seeded.json、fixed.json。Bandit 只抽查五条，未抽查报告不计入误报率。大模型审查范围、请求和发现保存在 `analyze/LLM`。

修复补丁在 `analyze/patches`；测试输出、覆盖率和触发输入在 `test`；CI 配置位于仓库根目录 `.github/workflows/ci.yml`。报告只保存在本地，不进入仓库。
