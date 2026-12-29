# FDM / FFF 线材专利补查与实施例整理

这个仓库供材料研发同事复用。可以先下载历史成果，也可以换一批公开号，建立自己的原件库和配方表。检索方案围绕助剂投料、制丝、打印、试样和对照展开。

| 你要做什么 | 从哪里开始 |
| --- | --- |
| 查以前的配方和原表 | [下载案例 ZIP](https://github.com/fyangmie/fdm-patent-workflow/releases/download/v1.0.0/fdm-case-20261224.zip)，完整解压，打开 `精筛_20261224/FDM精筛与实施例.xlsx` |
| 快速看已有结论 | [14 组对照结论](examples/对照结论.tsv) · [种子缺口](examples/种子状态.tsv) |
| 换材料、助剂或打印缺陷 | [检索方案](docs/检索方案.md) · [实际检索式](examples/检索式.tsv) · [复用手册](docs/复用手册.md) |
| 新建任务，下载 PDF 并生成 Excel | 按下方步骤操作。Linux 或 Windows 的 WSL 均可 |

历史案例共 86 个公开号，按已确认的申请号和 PCT 关系初并 79 组。14 组整理到样品层级，共 117 条样品及对照记录。未核实的同族、未取得的原件和测量局限保留在工作簿里。检索平台可能返回不同结果，示例以 2026 年 12 月的快照为准。

## 1. 安装

需要仓库读取权限。已配置 GitHub 凭据的同事可用以下命令。也可在 GitHub 选择 Code → Download ZIP，解压后在项目根目录打开终端。

```bash
git clone https://github.com/fyangmie/fdm-patent-workflow.git
cd fdm-patent-workflow
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

推荐 Python 3.11 或 3.12。若 Ubuntu 缺少 venv，先运行 `sudo apt install python3-venv`。每次重新打开终端后先进入项目并激活虚拟环境。

## 2. 不联网试跑

依赖安装完毕后，生成示例报告只读仓库里的 TSV，不需要专利网站、Poppler 或 OCR。

```bash
python workflow.py init runs/demo --demo
python workflow.py report runs/demo
```

打开 `runs/demo/report.xlsx`，核对 DOC 86 行、SMP 工艺 117 行、FML 投料 608 行、EVD 结果 739 行，均不含表头。这里是 9 张表的通用报告。示例原件没有随 Git 克隆，DOC 会显示“未下载”。需要查已下载的全文、证据页及完整 19 张表时，请用上方案例 ZIP。结果格包含文字、缺项和无法测试，不能把总行数当成有效测量数。

## 3. 跑两份真实专利

在 Ubuntu / WSL 安装 PDF 工具与中文、英文 OCR。macOS 可用 `brew install poppler tesseract tesseract-lang`。

```bash
sudo apt update
sudo apt install poppler-utils tesseract-ocr tesseract-ocr-chi-sim tesseract-ocr-eng
tesseract --list-langs
```

示例包含一份中国专利 PDF 直链和一份美国公开文本。首次运行受网站响应和扫描件页数影响。

```bash
python workflow.py init runs/quick
cp examples/quick.tsv runs/quick/patents.tsv
python workflow.py collect runs/quick --ocr
python workflow.py report runs/quick
```

查看 `runs/quick/status.tsv`。遇到待核项，仍可单独执行 report 导出现状。合法取得的 PDF 也可以直接放入 `runs/quick/inbox/`，如 `US20240044050A1.pdf`，再运行下列命令。离线模式绝不请求外网。

```bash
python workflow.py collect runs/quick --offline --ocr
python workflow.py report runs/quick
```

## 4. 给自己的课题建库

以 TPU 软丝送丝为例。新任务只需 init 一次，已有目录不会被覆盖。

```bash
python workflow.py init runs/tpu-feed
```

1. 参考检索方案选择材料、助剂和缺陷词。在专利平台检索，把日期、查询式、排序和实际查阅范围记入 `runs/tpu-feed/检索式.tsv`。
2. 在 `patents.tsv` 填写公开号、题名、检索来源和可选 PDF 直链，保留表头及制表符。可参考 [最小输入](examples/quick.tsv)。当前工具从公开号清单开始，平台搜索由使用者完成。
3. 运行以下两条命令。按需再运行 collect，已核号且 SHA-256 一致的文件会复用。
4. 回看原件，在任务目录的 DOC、SMP、FML、EVD 等 TSV 填入审核结果。再运行 report。**手工修订请写入 TSV**，每次报告生成会重写 report.xlsx。
5. 将整个任务目录交接，保留 pdf、text 和表格的相对位置。请勿把内部任务及凭据提交到代码库。

```bash
python workflow.py collect runs/tpu-feed --ocr
python workflow.py report runs/tpu-feed
```

程序处理下载、首页核号、文本提取、可选 OCR、哈希检查和表间关联验证。同族认定、实际投料、样品成型方式和证据等级由研究人员复核。[字段、失败恢复及交接清单](docs/复用手册.md) 给出了具体例子。

## 维护

- `templates/` 是空模板，`examples/` 是固定示例，`runs/` 是本机任务，默认由 Git 忽略。
- `python -m unittest discover -s tests -v` 可离线执行回归测试。
- [v1.0.0 发行页](https://github.com/fyangmie/fdm-patent-workflow/releases/tag/v1.0.0) 提供历史案例与校验文件。工具维护者如保有原始交付包，可运行 `python tools/release_case.py 原始包.zip dist/fdm-case-20261224.zip` 重新整理该快照。
- 仓库为私有。负责人在 Settings → Collaborators 中授予指定 GitHub 账号访问权限后，同事才可读取仓库和发行附件。
