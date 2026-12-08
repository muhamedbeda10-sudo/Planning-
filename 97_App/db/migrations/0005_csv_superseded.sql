-- 0005_csv_superseded (D171, review 03-12): the CSV contents a DATABASE edit replaced. A CSV that changed alone is taken
-- in (a git pull), but one that went BACK to a content the database already replaced is older, not newer (a server
-- redeploy restores the image's CSVs, a git checkout over an uncommitted export): the database keeps its rows and
-- writes the file again.
CREATE TABLE csv_superseded (
    table_name TEXT NOT NULL,       -- lib_tables.table_id
    sha256     TEXT NOT NULL,       -- of the CSV bytes with LF line endings (a checkout with CRLF is the same content)
    ts         TEXT NOT NULL,       -- UTC ISO time the database export replaced it
    PRIMARY KEY (table_name, sha256)
);
