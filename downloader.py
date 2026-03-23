import datetime
import os
import tempfile
from typing import Dict, List, Optional

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload

from config import MIME_TYPE_MAPPING, SCOPES, logger, FOLDER_MIME_TYPE


def _safe_join(base: str, name: str) -> str:
    """拼接路径并校验结果仍在 base 目录下，防止路径穿越"""
    sanitized = os.path.basename(name)
    if not sanitized:
        raise ValueError(f"非法文件名: {name}")
    result = os.path.realpath(os.path.join(base, sanitized))
    if not result.startswith(os.path.realpath(base) + os.sep) and result != os.path.realpath(base):
        raise ValueError(f"路径穿越: {name}")
    return result


class GoogleDriveDownloader:
    def __init__(self, skip_existing: bool = True, file_types: List[str] = None):
        self.service = self._initialize_service()
        self.skip_existing = skip_existing
        self.file_types = file_types
        self.total_files = 0
        self.updated_files = 0

    def _initialize_service(self):
        creds_file = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
        if not creds_file:
            raise ValueError("请设置GOOGLE_APPLICATION_CREDENTIALS环境变量")
        creds = service_account.Credentials.from_service_account_file(creds_file, scopes=SCOPES)
        return build("drive", "v3", credentials=creds)

    def list_folders(self) -> List[Dict]:
        try:
            # 获取所有文件夹
            result = self.service.files().list(
                q="mimeType='application/vnd.google-apps.folder'",
                pageSize=1000,
                fields="nextPageToken, files(id, name, mimeType, parents)",
            ).execute()
            folders = result.get("files", [])

            # 筛选出顶层文件夹（没有parents的文件夹）
            top_folders = [folder for folder in folders if "parents" not in folder]

            # 按名称排序
            top_folders.sort(key=lambda x: x["name"])

            return top_folders
        except HttpError as e:
            raise RuntimeError(f"获取目录列表失败: {e}")

    def select_folder(self, folders: List[Dict]) -> Optional[str]:
        if not folders:
            logger.warning("没有找到任何目录")
            return None

        logger.info("请选择要下载的目录:")
        for i, folder in enumerate(folders, 1):
            logger.info(f"{i}. {folder['name']}")

        try:
            choice = int(input("请输入目录编号: ")) - 1
            if 0 <= choice < len(folders):
                selected_folder = folders[choice]
                logger.info(f"已选择文件夹: {selected_folder['name']}")
                return selected_folder["id"]
        except ValueError:
            logger.warning("请输入有效的数字")
        return None

    def download_folder(self, folder_id: str, base_path: str = None):
        folder_info = self.service.files().get(fileId=folder_id, fields="name").execute()
        items = self._list_folder_items(folder_id)
        if not items:
            logger.debug(f"{base_path} 目录为空")
            return

        if base_path is None:
            base_path = os.path.join("data", folder_info["name"])

        for item in items:
            item_path = _safe_join(base_path, item["name"])
            if item["mimeType"] == "application/vnd.google-apps.folder":
                logger.debug(f"进入子目录: {item_path}")
                self.download_folder(item["id"], item_path)
            else:
                self._process_file(item, item_path)

        if base_path == os.path.join("data", folder_info["name"]):
            logger.info(f"总文件数\t{self.total_files}\t更新文件数\t{self.updated_files}")
            self.total_files = self.updated_files = 0

    def _list_folder_items(self, folder_id):
        # 构建查询条件
        query_conditions = []
        query_conditions.append(f"'{folder_id}' in parents")

        # 如果指定了文件类型,添加文件类型过滤
        if self.file_types:
            mime_type_conditions = []
            for file_type in self.file_types:
                mime_type_conditions.append(f"mimeType='{file_type}'")
            # 添加文件夹类型,以便递归遍历
            mime_type_conditions.append(f"mimeType='{FOLDER_MIME_TYPE}'")
            query_conditions.append(f"({' or '.join(mime_type_conditions)})")

        # 排除 .git 目录
        query_conditions.append("name != '.git'")

        query = " and ".join(query_conditions)
        logger.debug(f"Query: {query}")

        items = []
        page_token = None
        while True:
            # 获取文件列表
            results = self.service.files().list(
                q=query,
                pageSize=1000,
                fields="nextPageToken, files(id, name, mimeType)",
                pageToken=page_token
            ).execute()

            items.extend(results.get("files", []))
            page_token = results.get("nextPageToken")
            if not page_token:
                break

        return items

    def _process_file(self, item: Dict, file_path: str):
        allowed = self.file_types is None or item["mimeType"] in self.file_types
        if allowed and item["mimeType"] in MIME_TYPE_MAPPING:
            self.total_files += 1
            logger.debug(f"找到文件: {file_path}")
            os.makedirs(os.path.dirname(file_path), exist_ok=True)
            self._download_file(item, file_path)

    def _download_file(self, item: Dict, file_path: str):
        config = MIME_TYPE_MAPPING.get(item["mimeType"])
        if not config:
            logger.warning(f"不支持的文件类型: {item['mimeType']}")
            return

        filename = f"{file_path}{config['extension']}" if not file_path.lower().endswith(config['extension'].lower()) else file_path
        file_metadata = self._get_file_metadata(item["id"])

        if file_metadata and self._should_skip_download(filename, file_metadata["modifiedTime"], file_metadata.get("size", 0)):
            return

        try:
            if config.get("download_type") == "direct":
                self._perform_direct_download(item["id"], filename)
            else:
                file_size = int(file_metadata.get("size", 0))
                if file_size > 50 * 1024 * 1024:
                    logger.info(f"文件过大，尝试分块下载: {filename} (大小: {file_size/1024/1024:.2f}MB)")
                    self._perform_chunked_export_download(item["id"], config["export_type"], filename, file_size)
                else:
                    self._perform_export_download(item["id"], config["export_type"], filename)

            self.updated_files += 1
            if file_metadata:
                self._update_file_timestamp(filename, file_metadata["modifiedTime"])
        except (HttpError, OSError) as e:
            logger.error(f"下载 {filename} 时出错: {e}")

    def _should_skip_download(self, filename: str, modified_time: str, file_size: int) -> bool:
        if not self.skip_existing or not os.path.exists(filename):
            return False

        try:
            existing_mtime = os.path.getmtime(filename)
            file_mtime = datetime.datetime.strptime(modified_time, "%Y-%m-%dT%H:%M:%S.%fZ").timestamp()
            if abs(existing_mtime - file_mtime) <= 1:
                logger.debug(f"{filename} 未修改，跳过下载")
                return True
            logger.info(f"{filename} 需要更新")
            return False
        except (OSError, ValueError) as e:
            logger.warning(f"检查文件 {filename} 状态时出错: {e}")
            return False

    def _perform_direct_download(self, file_id: str, filename: str):
        fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(filename))
        try:
            request = self.service.files().get_media(fileId=file_id)
            with os.fdopen(fd, "wb") as fh:
                fd = -1
                downloader = MediaIoBaseDownload(fh, request)
                done = False
                while not done:
                    status, done = downloader.next_chunk()
                    logger.debug(f"直接下载 {filename}: {int(status.progress() * 100)}%")
            os.replace(tmp_path, filename)
            tmp_path = None
        except HttpError as e:
            logger.error(f"直接下载 {filename} 时 API 出错: {e}")
            raise
        except OSError as e:
            logger.error(f"直接下载 {filename} 时 IO 出错: {e}")
            raise
        finally:
            if fd >= 0:
                os.close(fd)
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

    def _perform_chunked_export_download(self, file_id: str, mime_type: str, filename: str, file_size: int):
        fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(filename))
        try:
            chunk_size = 10 * 1024 * 1024
            start_byte = 0
            with os.fdopen(fd, "wb") as fh:
                fd = -1
                while start_byte < file_size:
                    end_byte = min(start_byte + chunk_size - 1, file_size - 1)
                    headers = {"Range": f"bytes={start_byte}-{end_byte}"}
                    request = self.service.files().export_media(fileId=file_id, mimeType=mime_type)
                    request.headers.update(headers)
                    downloader = MediaIoBaseDownload(fh, request)
                    done = False
                    while not done:
                        status, done = downloader.next_chunk()
                        progress = (start_byte + status.resumable_progress) / file_size
                        logger.info(f"分块下载 {filename}: {int(progress * 100)}%")
                    start_byte = end_byte + 1
            os.replace(tmp_path, filename)
            tmp_path = None
        except HttpError as e:
            logger.error(f"分块下载 {filename} 时 API 出错: {e}")
            raise
        except OSError as e:
            logger.error(f"分块下载 {filename} 时 IO 出错: {e}")
            raise
        finally:
            if fd >= 0:
                os.close(fd)
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

    def _perform_export_download(self, file_id: str, mime_type: str, filename: str):
        fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(filename))
        try:
            request = self.service.files().export_media(fileId=file_id, mimeType=mime_type)
            with os.fdopen(fd, "wb") as fh:
                fd = -1
                downloader = MediaIoBaseDownload(fh, request)
                done = False
                while not done:
                    status, done = downloader.next_chunk()
                    logger.info(f"导出下载 {filename}: {int(status.progress() * 100)}%")
            os.replace(tmp_path, filename)
            tmp_path = None
        except KeyboardInterrupt:
            logger.warning(f"\n下载被中断: {filename}")
            raise
        except HttpError as e:
            logger.error(f"导出下载 {filename} 时 API 出错: {e}")
            raise
        except OSError as e:
            logger.error(f"导出下载 {filename} 时 IO 出错: {e}")
            raise
        finally:
            if fd >= 0:
                os.close(fd)
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

    def _get_file_metadata(self, file_id: str) -> Optional[Dict]:
        try:
            result = self.service.files().get(fileId=file_id, fields="modifiedTime,size").execute()
            if "modifiedTime" not in result:
                result["modifiedTime"] = None
            if "size" not in result or result["size"] is None:
                result["size"] = "0"
            return result
        except HttpError as e:
            logger.error(f"获取文件元数据时出错: {e}")
            return {"modifiedTime": None, "size": "0"}

    def _update_file_timestamp(self, filename: str, modified_time: str):
        try:
            file_mtime = datetime.datetime.strptime(modified_time, "%Y-%m-%dT%H:%M:%S.%fZ").timestamp()
            os.utime(filename, (file_mtime, file_mtime))
        except (OSError, ValueError) as e:
            logger.error(f"更新文件时间戳时出错: {e}")