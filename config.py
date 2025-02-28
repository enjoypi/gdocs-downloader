import logging
from typing import List, Dict

SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]
FOLDER_MIME_TYPE = "application/vnd.google-apps.folder"

MIME_TYPE_MAPPING = {
    # 文档格式
    "application/vnd.google-apps.document": {
        "export_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "extension": ".docx",
        "category": "document",
    },
    "application/msword": {
        "download_type": "direct",
        "extension": ".doc",
        "category": "document",
    },
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": {
        "download_type": "direct",
        "extension": ".docx",
        "category": "document",
    },
    # 表格格式
    "application/vnd.google-apps.spreadsheet": {
        "export_type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "extension": ".xlsx",
        "category": "spreadsheet",
    },
    "application/vnd.ms-excel": {
        "download_type": "direct",
        "extension": ".xls",
        "category": "spreadsheet",
    },
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": {
        "download_type": "direct",
        "extension": ".xlsx",
        "category": "spreadsheet",
    },
    # 演示文稿格式
    "application/vnd.google-apps.presentation": {
        "export_type": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "extension": ".pptx",
        "category": "presentation",
    },
    "application/vnd.ms-powerpoint": {
        "download_type": "direct",
        "extension": ".ppt",
        "category": "presentation",
    },
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": {
        "download_type": "direct",
        "extension": ".pptx",
        "category": "presentation",
    },
    # PDF格式
    "application/pdf": {
        "download_type": "direct",
        "extension": ".pdf",
        "category": "pdf",
    },
}

def get_mime_types_by_category(category: str) -> List[str]:
    """根据类别获取MIME类型列表"""
    return [
        mime_type
        for mime_type, config in MIME_TYPE_MAPPING.items()
        if config.get("category") == category
    ]

# 默认下载所有办公文档格式
DEFAULT_FILE_TYPES = (
    get_mime_types_by_category("document")
    + get_mime_types_by_category("spreadsheet")
    + get_mime_types_by_category("presentation")
)

# 只下载表格文件
SHEETS_FILE_TYPES = get_mime_types_by_category("spreadsheet")

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler()],
)