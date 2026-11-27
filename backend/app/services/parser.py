import io
from pathlib import Path
import fitz  # PyMuPDF
from docx import Document


class ResumeParseError(Exception):
    pass


SUPPORTED_RESUME_EXTENSIONS = {".pdf", ".docx", ".doc", ".png", ".jpg", ".jpeg", ".txt"}


def extract_resume_text(file_name: str, data: bytes) -> str:
    ext = Path(file_name).suffix.lower()
    if ext not in SUPPORTED_RESUME_EXTENSIONS:
        raise ResumeParseError(f"不支持的文件格式: {ext}")

    if not data:
        raise ResumeParseError("文件内容为空")

    if ext == ".txt":
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = data.decode("gbk", errors="ignore")
        if not text.strip():
            raise ResumeParseError("文本内容为空")
        return text.strip()

    if ext == ".pdf":
        try:
            doc = fitz.open(stream=data, filetype="pdf")
        except Exception as exc:
            raise ResumeParseError(f"PDF 文件损坏或无法打开: {exc}") from exc

        if doc.needs_pass:
            raise ResumeParseError("PDF 文件已加密，无法解析，请解除密码或手动录入")

        pages_text = []
        for page in doc:
            pages_text.append(page.get_text("text"))
        combined = "\n".join(pages_text).strip()
        if not combined:
            raise ResumeParseError("PDF 为纯扫描图片且当前未配置 OCR 引擎，请手动录入或上传可复制文本的简历")
        return combined

    if ext == ".docx":
        try:
            doc = Document(io.BytesIO(data))
        except Exception as exc:
            raise ResumeParseError(f"DOCX 文件损坏或无法读取: {exc}") from exc
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    paragraphs.append(row_text)
        combined = "\n".join(paragraphs).strip()
        if not combined:
            raise ResumeParseError("DOCX 文件内容为空")
        return combined

    if ext == ".doc":
        # Legacy .doc binary: best-effort printable text extraction
        decoded = data.decode("utf-8", errors="ignore")
        if len(decoded.strip()) < 20:
            raise ResumeParseError("旧版 .doc 格式暂不支持直接解析，请另存为 .docx 或 .pdf 后重新上传")
        return decoded.strip()

    if ext in {".png", ".jpg", ".jpeg"}:
        raise ResumeParseError("图片简历需要 OCR 引擎识别（当前环境未检测到可用 OCR 服务），请手动录入基础信息或上传 PDF/DOCX")

    raise ResumeParseError("无法识别的简历格式")
