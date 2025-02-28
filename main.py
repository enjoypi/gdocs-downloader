#!env python
import argparse
import traceback

from config import DEFAULT_FILE_TYPES, SHEETS_FILE_TYPES, logger
from downloader import GoogleDriveDownloader


def main():
    parser = argparse.ArgumentParser(description="从Google Drive下载文档")
    parser.add_argument("--all", action="store_true", help="下载所有文件类型")
    parser.add_argument("--force", action="store_true", help="强制重新下载已有文件")
    parser.add_argument("--sheets", action="store_true", help="只下载表格文件")
    args = parser.parse_args()

    try:
        file_types = None
        if args.all:
            file_types = None
        elif args.sheets:
            file_types = SHEETS_FILE_TYPES
        else:
            file_types = DEFAULT_FILE_TYPES

        downloader = GoogleDriveDownloader(
            skip_existing=not args.force,
            file_types=file_types,
        )
        folders = downloader.list_folders()
        folder_id = downloader.select_folder(folders)
        if folder_id:
            logger.info(f"已选择文件夹ID: {folder_id}")
            downloader.download_folder(folder_id)
    except Exception as e:
        logger.error(f"程序运行出错: {str(e)}")
        logger.debug(traceback.format_exc())


if __name__ == "__main__":
    main()
