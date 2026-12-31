"""Build an editable DOCX from docs/BAO_CAO_QUA_TRINH_PHAT_TRIEN.md (stdlib only)."""
from __future__ import annotations
import re
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "BAO_CAO_QUA_TRINH_PHAT_TRIEN.md"
OUTPUT = ROOT / "docs" / "Bao_cao_qua_trinh_phat_trien_Badminton3D.docx"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
ET.register_namespace("w", W)
ET.register_namespace("r", R)
def w(n): return f"{{{W}}}{n}"

doc = ET.Element(w("document")); body = ET.SubElement(doc, w("body"))
external_rels = []
def add_run(p, text, *, bold=False, italic=False, code=False, size=None, color=None):
    r = ET.SubElement(p, w("r")); rp = ET.SubElement(r, w("rPr"))
    if bold: ET.SubElement(rp, w("b"))
    if italic: ET.SubElement(rp, w("i"))
    if code:
        ET.SubElement(rp, w("rFonts"), {w("ascii"):"Consolas",w("hAnsi"):"Consolas"})
        ET.SubElement(rp, w("color"), {w("val"):"5A3E85"})
    if size: ET.SubElement(rp, w("sz"), {w("val"):str(size)})
    if color: ET.SubElement(rp, w("color"), {w("val"):color})
    t = ET.SubElement(r, w("t"))
    if text[:1].isspace() or text[-1:].isspace(): t.set("{http://www.w3.org/XML/1998/namespace}space","preserve")
    t.text = text
    return r

def inline(p, text, *, table_cell=False):
    pattern = re.compile(r"(\*\*.*?\*\*|`[^`]+`|\[[^\]]+\]\(https?://[^)]+\))")
    pos = 0
    for m in pattern.finditer(text):
        if m.start() > pos: add_run(p, text[pos:m.start()])
        token = m.group(0)
        if token.startswith("**"): add_run(p, token[2:-2], bold=True)
        elif token.startswith("`"): add_run(p, token[1:-1], code=True)
        else:
            label, url = re.match(r"\[([^\]]+)\]\((https?://[^)]+)\)", token).groups()
            rid = f"rId{len(external_rels)+3}"; external_rels.append((rid,url))
            h = ET.SubElement(p,w("hyperlink"),{f"{{{R}}}id":rid})
            add_run(h,label,color="0563C1")
        pos = m.end()
    if pos < len(text): add_run(p,text[pos:])

def paragraph(text="", style=None, *, shading=None, before=None, after=None):
    p=ET.SubElement(body,w("p")); pp=ET.SubElement(p,w("pPr"))
    if style: ET.SubElement(pp,w("pStyle"),{w("val"):style})
    if shading: ET.SubElement(pp,w("shd"),{w("fill"):shading,w("val"):"clear"})
    spacing={}
    if before is not None: spacing["before"]=str(before)
    if after is not None: spacing["after"]=str(after)
    if spacing: ET.SubElement(pp,w("spacing"),spacing)
    inline(p,text)
    return p

def add_table(rows):
    if not rows: return
    tbl=ET.SubElement(body,w("tbl")); tp=ET.SubElement(tbl,w("tblPr"))
    ET.SubElement(tp,w("tblW"),{w("w"):"9360",w("type"):"dxa"})
    ET.SubElement(tp,w("tblLayout"),{w("type"):"fixed"})
    borders=ET.SubElement(tp,w("tblBorders"))
    for edge in ("top","left","bottom","right","insideH","insideV"):
        ET.SubElement(borders,w(edge),{w("val"):"single",w("sz"):"4",w("space"):"0",w("color"):"C9D8D0"})
    count=max(len(row) for row in rows); width=9360//count
    grid=ET.SubElement(tbl,w("tblGrid"))
    for _ in range(count): ET.SubElement(grid,w("gridCol"),{w("w"):str(width)})
    for ri,row in enumerate(rows):
        tr=ET.SubElement(tbl,w("tr"))
        if ri==0: ET.SubElement(ET.SubElement(tr,w("trPr")),w("tblHeader"))
        for ci,val in enumerate(row):
            tc=ET.SubElement(tr,w("tc")); tcp=ET.SubElement(tc,w("tcPr"))
            ET.SubElement(tcp,w("tcW"),{w("w"):str(width),w("type"):"dxa"})
            if ri==0: ET.SubElement(tcp,w("shd"),{w("fill"):"0B3D2E",w("val"):"clear"})
            p=ET.SubElement(tc,w("p")); pp=ET.SubElement(p,w("pPr")); ET.SubElement(pp,w("spacing"),{w("before"):"35",w("after"):"35",w("line"):"220"})
            inline(p,val)
            if ri==0:
                for r in p.findall(w("r")):
                    rp=r.find(w("rPr"))
                    if rp is None: rp=ET.SubElement(r,w("rPr"))
                    ET.SubElement(rp,w("b")); ET.SubElement(rp,w("color"),{w("val"):"FFFFFF"})
    paragraph("")

def cells(line): return [c.strip() for c in line.strip().strip("|").split("|")]

lines=SOURCE.read_text(encoding="utf-8-sig").splitlines()
i=0; first_h1=True; first_h2=True
while i<len(lines):
    line=lines[i].rstrip()
    if not line.strip(): i+=1; continue
    if line.startswith("```"):
        code=[]; i+=1
        while i<len(lines) and not lines[i].startswith("```"): code.append(lines[i]); i+=1
        p=paragraph("\n".join(code),"Code",shading="F2F4F5",before=60,after=100); i+=1; continue
    if line.startswith("|"):
        group=[]
        while i<len(lines) and lines[i].strip().startswith("|"):
            row=cells(lines[i])
            if not all(re.fullmatch(r"[-: ]+",c or "-") for c in row): group.append(row)
            i+=1
        add_table(group); continue
    m=re.match(r"^(#{1,3})\s+(.*)$",line)
    if m:
        level=len(m.group(1)); text=m.group(2)
        if level==1 and first_h1: paragraph(text,"Title"); first_h1=False
        elif level==2 and first_h2 and "Từ video đầu vào" in text: paragraph(text,"Subtitle"); first_h2=False
        else: paragraph(text,f"Heading{level}")
        i+=1; continue
    if line.startswith("> "):
        paragraph(line[2:].strip(),"Quote"); i+=1; continue
    if line.startswith("- ") or line.startswith("* "):
        p=ET.SubElement(body,w("p")); pp=ET.SubElement(p,w("pPr")); ET.SubElement(pp,w("pStyle"),{w("val"):"Normal"}); ET.SubElement(pp,w("ind"),{w("left"):"360",w("hanging"):"180"}); add_run(p,"•  "); inline(p,line[2:]); i+=1; continue
    paragraph(line)
    i+=1

sect=ET.SubElement(body,w("sectPr"))
ET.SubElement(sect,w("footerReference"),{w("type"):"default",f"{{{R}}}id":"rId2"})
ET.SubElement(sect,w("pgSz"),{w("w"):"11906",w("h"):"16838"})
ET.SubElement(sect,w("pgMar"),{w("top"):"1050",w("right"):"1120",w("bottom"):"1050",w("left"):"1120",w("header"):"500",w("footer"):"500",w("gutter"):"0"})

styles=ET.Element(w("styles"))
def style(sid,name,size,color="222222",bold=False,before=0,after=120):
    s=ET.SubElement(styles,w("style"),{w("type"):"paragraph",w("styleId"):sid}); ET.SubElement(s,w("name"),{w("val"):name})
    if sid!="Normal": ET.SubElement(s,w("basedOn"),{w("val"):"Normal"})
    rp=ET.SubElement(s,w("rPr")); ET.SubElement(rp,w("rFonts"),{w("ascii"):"Aptos",w("hAnsi"):"Aptos",w("eastAsia"):"Aptos"}); ET.SubElement(rp,w("sz"),{w("val"):str(size)}); ET.SubElement(rp,w("color"),{w("val"):color})
    if bold: ET.SubElement(rp,w("b"))
    pp=ET.SubElement(s,w("pPr")); ET.SubElement(pp,w("spacing"),{w("before"):str(before),w("after"):str(after),w("line"):"270"})
    if sid.startswith("Heading"): ET.SubElement(pp,w("keepNext"))
style("Normal","Normal",20)
style("Title","Title",40,"0B3D2E",True,900,220)
style("Subtitle","Subtitle",27,"0E7A56",True,0,260)
style("Heading1","heading 1",30,"0B3D2E",True,320,160)
style("Heading2","heading 2",24,"0E7A56",True,240,100)
style("Heading3","heading 3",22,"0E7A56",True,180,80)
style("Code","Code",18,"333333",False,60,100)
style("Quote","Quote",20,"4B5563",False,100,120)

footer=ET.Element(w("ftr")); fp=ET.SubElement(footer,w("p")); fpp=ET.SubElement(fp,w("pPr")); ET.SubElement(fpp,w("jc"),{w("val"):"center"})
add_run(fp,"Badminton3D  •  Báo cáo quá trình phát triển  •  ",size=16,color="666666")
for kind,text in [("begin",None),(None," PAGE "),("separate",None),(None,"1"),("end",None)]:
    r=ET.SubElement(fp,w("r"))
    if kind: ET.SubElement(r,w("fldChar"),{w("fldCharType"):kind})
    else: ET.SubElement(r,w("instrText"),{"{http://www.w3.org/XML/1998/namespace}space":"preserve"}).text=text

rels=ET.Element(f"{{{REL}}}Relationships")
for rid,target,typ in [("rId1","styles.xml","http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles"),("rId2","footer1.xml","http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer")]: ET.SubElement(rels,f"{{{REL}}}Relationship",{"Id":rid,"Type":typ,"Target":target})
for rid,url in external_rels: ET.SubElement(rels,f"{{{REL}}}Relationship",{"Id":rid,"Type":"http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink","Target":url,"TargetMode":"External"})
cts=ET.Element(f"{{{CT}}}Types")
ET.SubElement(cts,f"{{{CT}}}Default",{"Extension":"rels","ContentType":"application/vnd.openxmlformats-package.relationships+xml"})
ET.SubElement(cts,f"{{{CT}}}Default",{"Extension":"xml","ContentType":"application/xml"})
for part,ctype in [("document.xml","application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"),("styles.xml","application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"),("footer1.xml","application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml")]: ET.SubElement(cts,f"{{{CT}}}Override",{"PartName":f"/word/{part}","ContentType":ctype})
package_rels=ET.Element(f"{{{REL}}}Relationships"); ET.SubElement(package_rels,f"{{{REL}}}Relationship",{"Id":"rId1","Type":"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument","Target":"word/document.xml"})
core='''<?xml version="1.0" encoding="UTF-8" standalone="yes"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Báo cáo quá trình phát triển Badminton3D</dc:title><dc:creator>Badminton3D Project</dc:creator><dc:subject>Quy trình, kỹ thuật, kết quả và giới hạn</dc:subject></cp:coreProperties>'''
with ZipFile(OUTPUT,"w",ZIP_DEFLATED) as z:
    z.writestr("[Content_Types].xml",ET.tostring(cts,encoding="utf-8",xml_declaration=True))
    z.writestr("_rels/.rels",ET.tostring(package_rels,encoding="utf-8",xml_declaration=True))
    z.writestr("docProps/core.xml",core)
    z.writestr("word/document.xml",ET.tostring(doc,encoding="utf-8",xml_declaration=True))
    z.writestr("word/styles.xml",ET.tostring(styles,encoding="utf-8",xml_declaration=True))
    z.writestr("word/_rels/document.xml.rels",ET.tostring(rels,encoding="utf-8",xml_declaration=True))
    z.writestr("word/footer1.xml",ET.tostring(footer,encoding="utf-8",xml_declaration=True))
print(OUTPUT)
