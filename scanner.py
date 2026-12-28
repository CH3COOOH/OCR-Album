import os
from azstd_py import afile
from pathlib import Path
import pathdb
import ocr

class Scanner:
    def __init__(self, dir_root, db_fname, config_path=None):
        self.root = dir_root
        self.db = pathdb.PathDB(fname=db_fname)
        self.config_path = config_path
        self.ocr = None
        self.tree = None

    def create_tree(self):
        self.tree = afile.fileLstMaker(
            self.root,
            filter_=['.jpg', '.png', '.jpeg', '.webp', '.heic', '.heif'],
        )
        return self.tree
    
    def create_db(self, batch_size=10, progress_callback=None, force_rebuild=False):
        if force_rebuild and os.path.exists(self.db.db_fname):
            os.remove(self.db.db_fname)
            self.db = pathdb.PathDB(fname=self.db.db_fname)

        if self.ocr == None:
            self.ocr = ocr.OCRFactory(config_path=self.config_path)
        batch = []
        n_files = len(self.tree)
        n_record = 0
        root_path = Path(self.root).resolve()
        for img in self.tree:
            n_record += 1
            if progress_callback:
                progress_callback(n_record, n_files)
            print(f"Reading: {n_record}/{n_files}")
            text = self.ocr.img2Text(img)
            if text == '':
                continue
            img_path = Path(img)
            img_rel = img_path.resolve().relative_to(root_path).as_posix()
            if batch_size == 1:
                if self.db.add_record(img_rel, text) != 0:
                    print('**Unable to insert record: ' + img_rel)
                continue
            batch.append([img_rel, text])
            if len(batch) == batch_size:
                if self.db.add_records(batch) != 0:
                    print('**Unable to insert batch')
                batch = []
        if len(batch) != 0:
            if self.db.add_records(batch) != 0:
                print('**Unable to insert batch')
        return 0
    
    def query(self, keyword):
        return self.db.search_by_text(keyword)
    
    def update_db(self, batch_size=10, progress_callback=None):
        """Update database: add new files and remove deleted files."""
        if self.ocr is None:
            self.ocr = ocr.OCRFactory(config_path=self.config_path)
        
        # Get current files in tree
        root_path = Path(self.root).resolve()
        new_files = set()
        for img in self.tree:
            img_path = Path(img).resolve()
            img_rel = img_path.relative_to(root_path).as_posix()
            new_files.add(img_rel)
        
        # Get existing files from database
        existing_files = set()
        import sqlite3
        conn_db = sqlite3.connect(self.db.db_fname)
        c = conn_db.cursor()
        result = list(c.execute(f"SELECT HASH FROM {self.db.db.table_name}"))
        for row in result:
            existing_files.add(row[0])
        conn_db.close()
        
        total_ops = len(new_files) + len(existing_files)
        current_op = 0
        
        # Add new files
        for img_rel in new_files:
            if img_rel not in existing_files:
                img_path = self.root + '\\' + img_rel.replace('/', '\\')
                text = self.ocr.img2Text(img_path)
                if text != '':
                    self.db.add_record(img_rel, text)
            current_op += 1
            if progress_callback:
                progress_callback(current_op, total_ops, f"Adding new file: {img_rel}")
        
        # Remove deleted files
        for db_file in existing_files:
            if db_file not in new_files:
                self.db.delete_path(db_file)
            current_op += 1
            if progress_callback:
                progress_callback(current_op, total_ops, f"Removing deleted file: {db_file}")
        
        return 0

if __name__ == '__main__':
    dbh = Scanner('test_img', 'testimgdb.db')
    print(dbh.create_tree())
    print(dbh.create_db())
    print(dbh.query('哈耶克'))