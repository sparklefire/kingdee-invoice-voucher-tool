"""生成演示样例发票文件（XML / 文本PDF / OFD / 图片）。"""
import io
import zipfile
from pathlib import Path

from lxml import etree
OUT = Path(__file__).parent / "发票样例"

INVOICES = [
    dict(no="26422000004319828836", buyer="成都蛮又多信息科技有限公司",
         date="2026年12月02日", amount="276906.38", tax="8307.19", total="285213.57",
         item="*无形资产*版权使用费", seller="武汉浙三爷文化创意有限公司"),
    dict(no="26422000004319828837", buyer="成都蛮又多信息科技有限公司",
         date="2026年12月05日", amount="10000.00", tax="600.00", total="10600.00",
         item="*信息技术服务*技术服务费", seller="武汉浙三爷文化创意有限公司"),
    dict(no="26422000004319828838", buyer="武汉长江大桥科技有限公司",
         date="2026年12月06日", amount="50000.00", tax="3000.00", total="53000.00",
         item="*电子产品*设备销售", seller="武汉浙三爷文化创意有限公司"),
]


def make_xml(inv: dict) -> bytes:
    root = etree.Element("EInvoice")
    gi = etree.SubElement(root, "GeneralInput")

    def field(parent, name, value):
        it = etree.SubElement(parent, "InvoiceItemBase")
        n = etree.SubElement(it, "Name"); n.text = name
        v = etree.SubElement(it, "Value"); v.text = value

    field(gi, "买方名称", inv["buyer"])
    field(gi, "销售方名称", inv["seller"])
    field(gi, "开票日期", inv["date"])
    field(gi, "发票号码", inv["no"])
    field(gi, "合计金额", inv["amount"])
    field(gi, "合计税额", inv["tax"])
    field(gi, "价税合计", inv["total"])
    field(gi, "票据信息", "数电发票（增值税专用发票）")
    items = etree.SubElement(gi, "Item")
    field(items, "项目名称", inv["item"])
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8")


def make_text_pdf(inv: dict, path: Path):
    import fitz
    doc = fitz.open()
    page = doc.new_page(width=210, height=320)
    lines = [
        "电子发票（增值税专用发票）",
        f"发票号码：{inv['no']}",
        f"开票日期：{inv['date']}",
        f"购买方名称：{inv['buyer']}",
        f"销售方名称：{inv['seller']}",
        "货物或应税劳务、服务名称：",
        f"  {inv['item']}",
        f"合计  ¥{inv['amount']}  ¥{inv['tax']}",
        f"价税合计（小写）¥{inv['total']}",
        "开票人：张三",
    ]
    y = 40
    for line in lines:
        page.insert_text((20, y), line, fontsize=10, fontname="china-s")
        y += 18
    doc.save(str(path))
    doc.close()


def make_ofd(inv: dict, path: Path):
    """OFD：ZIP 包，内嵌与 XML 样例相同的发票数据。"""
    xml_data = make_xml(inv)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("OFD.xml", '<?xml version="1.0"?><OFD><DocBody/></OFD>')
        zf.writestr("Doc_0/Invoice.xml", xml_data)


def make_image(inv: dict, path: Path):
    """渲染文本 PDF 为 PNG 作为 OCR 演示样例。"""
    import fitz
    tmp_pdf = path.with_suffix(".tmp.pdf")
    make_text_pdf(inv, tmp_pdf)
    doc = fitz.open(str(tmp_pdf))
    page = doc[0]
    pix = page.get_pixmap(dpi=200)
    pix.save(str(path))
    doc.close()
    tmp_pdf.unlink()


def main():
    OUT.mkdir(exist_ok=True)
    for i, inv in enumerate(INVOICES, 1):
        base = OUT / f"发票{i}_{inv['buyer']}"
        (base.with_suffix(".xml")).write_bytes(make_xml(inv))
        make_text_pdf(inv, base.with_suffix(".pdf"))
        make_ofd(inv, base.with_suffix(".ofd"))
        make_image(inv, base.with_suffix(".png"))
    print(f"已生成样例到 {OUT}")


if __name__ == "__main__":
    main()
