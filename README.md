# 发票导入金蝶 Excel 工具

把发票文件（图片 / PDF / OFD / XML）自动整理成金蝶 KIS 总账可导入的凭证 Excel 文件。

## 功能

- 输入多个发票文件，支持图片（JPG/JPEG/PNG 等）、PDF、OFD、XML。
- 按购买方公司分组，同一购买方公司的所有发票合并输出到一个 `.xlsx` 文件。
- 一张发票生成一条凭证，分录方向：

```text
借：应收账款
贷：主营业务收入
贷：应交税金——销项税额
```

- 输出字段对齐 `KIS旗舰版.xlsx` 模板（36 个字段）。
- 每张凭证校验借方合计 = 贷方合计；价税合计与（不含税金额 + 税额）不一致时报警。
- 输出 `校验报告.xlsx`，汇总解析告警、关键信息不全、借贷不平、重复发票等问题。
- 科目代码不写死，由 `config.yaml` + `科目.xls` 科目资料驱动；正式交付以客户金蝶账套导出的科目表为准。

## 环境要求

- Python 3.9+
- 图片/PDF 识别需要 `tesseract`（含 `chi_sim` 语言包）：`brew install tesseract tesseract-lang`

## 安装

```bash
pip install -r requirements.txt
```

## 配置

`config.yaml` 包含三类科目映射与默认输出参数：

```yaml
accounts:
  receivable: "1122"        # 应收账款（借方）
  revenue: "6001"           # 主营业务收入（贷方）
  tax: "2221.17"            # 销项税额（贷方），需在科目表中存在

defaults:
  start_voucher_no: 1
  duplicate_policy: "warn"  # warn=保留并告警，skip=跳过重复，error=保留但报错
```

科目代码必须在科目资料（`科目.xls` 或客户导出的科目表）中存在，否则工具报错。
当前 `科目.xls` 中没有"销项税额"明细科目，默认使用 `2221.17`，待专业会计确认后修改。

## 使用

```bash
python -m invoice2kingdee 发票目录/ -o 输出目录/
```

可选参数：

```text
--accounts 科目.xls 或客户导出的科目表文件（xlsx/xls/csv）
--config config.yaml
--voucher-word 凭证字（默认：记）
--maker 制单人（默认：Manager）
```

## 项目结构

```text
invoice2kingdee/
  __init__.py
  __main__.py      # CLI 入口
  models.py        # 发票数据模型
  parsers/         # 各格式解析器（xml/文本pdf/ofd/图片OCR）
  ocr.py           # tesseract 封装
  chart.py         # 科目资料加载与校验
  config.py        # 配置加载
  generator.py     # 凭证生成、Excel 输出与校验报告
tests/             # pytest 单元测试
samples/           # 演示样例生成器
```
