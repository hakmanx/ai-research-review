"""R06. One embedded DOCX, no file input, remote relationships or model adapter."""
from hashlib import sha256
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZipInfo

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006"
MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml"
MAIN = "word/document.xml"
COMMENTS = "word/comments.xml"


def _pack(parts):
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for path, text in parts.items():
            archive.writestr(ZipInfo(path, (2000, 1, 1, 0, 0, 0)), text.encode())
    return buffer.getvalue()


def _relation(kind, target):
    return (f'<Relationships xmlns="{PACKAGE}/relationships">'
            f'<Relationship Id="rId1" Type="{REL}/{kind}" Target="{target}"/></Relationships>')


ORIGINAL = _pack({
    "[Content_Types].xml": f'''<Types xmlns="{PACKAGE}/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Override PartName="/{MAIN}" ContentType="{MIME}.document.main+xml"/>
<Override PartName="/{COMMENTS}" ContentType="{MIME}.comments+xml"/>
</Types>''',
    "_rels/.rels": _relation("officeDocument", MAIN),
    "word/_rels/document.xml.rels": _relation("comments", "comments.xml"),
    MAIN: f'''<w:document xmlns:w="{W[1:-1]}"><w:body>
<w:p><w:commentRangeStart w:id="1"/><w:r><w:t xml:space="preserve">Мощность </w:t></w:r>
<w:del w:id="11" w:author="Автор А"><w:r><w:delText>2</w:delText></w:r></w:del>
<w:ins w:id="12" w:author="Автор Б"><w:r><w:t>2,5</w:t></w:r></w:ins>
<w:r><w:t xml:space="preserve"> МВт.</w:t></w:r><w:commentRangeEnd w:id="1"/>
<w:r><w:commentReference w:id="1"/></w:r></w:p>
<w:p><w:commentRangeStart w:id="2"/><w:r><w:t>Длительность 4 ч.</w:t></w:r>
<w:commentRangeEnd w:id="2"/><w:r><w:commentReference w:id="2"/></w:r></w:p>
</w:body></w:document>''',
    COMMENTS: f'''<w:comments xmlns:w="{W[1:-1]}">
<w:comment w:id="1" w:author="Автор А"><w:p><w:r><w:t>Сверить мощность.</w:t></w:r></w:p></w:comment>
<w:comment w:id="2" w:author="Автор Б"><w:p><w:r><w:t>Уточнить интервал.</w:t></w:r></w:p></w:comment>
</w:comments>''',
})
ORIGINAL_HASH = sha256(ORIGINAL).hexdigest()


def document(annotated):
    """Append a point comment at the end of paragraph 2 in this known fixture only."""
    if not annotated:
        return ORIGINAL
    with ZipFile(BytesIO(ORIGINAL)) as archive:
        parts = {path: archive.read(path).decode() for path in archive.namelist()}
    parts[MAIN] = parts[MAIN].replace('</w:p>\n</w:body>',
        '<w:r><w:commentReference w:id="3"/></w:r></w:p>\n</w:body>')
    parts[COMMENTS] = parts[COMMENTS].replace('</w:comments>',
        '<w:comment w:id="3" w:author="DEMO"><w:p><w:r><w:t>Проверить постоянство нагрузки.</w:t>'
        '</w:r></w:p></w:comment></w:comments>')
    return _pack(parts)


def inspect(annotated):
    data = document(annotated)
    with ZipFile(BytesIO(data)) as archive:
        body = ET.fromstring(archive.read(MAIN))
        comments = ET.fromstring(archive.read(COMMENTS))
    paragraphs = body.findall(f"{W}body/{W}p")
    anchors = {ref.attrib[W+"id"]: i for i, p in enumerate(paragraphs, 1)
               for ref in p.iter(W+"commentReference")}
    facts = [[f"Абзац {i}", "".join(t.text for t in p.iter(W+"t"))]
             for i, p in enumerate(paragraphs, 1)]
    for tag, label in (("del", "Удаление"), ("ins", "Вставка")):
        for edit in body.iter(W+tag):
            facts.append([label + " " + edit.attrib[W+"id"], edit.attrib[W+"author"] + " · " +
                          "".join(edit.itertext())])
    for comment in comments:
        key = comment.attrib[W+"id"]
        facts.append([f"К{key} · абзац {anchors[key]}", comment.attrib[W+"author"] + " · " +
                      "".join(comment.itertext())])
    return facts + [["SHA-256 · DOCX", sha256(data).hexdigest()]]
