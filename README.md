# このリポジトリについて

2025年9月27日の社内勉強会発表の過程で作成した検証コードです

- duck-bunko.py
    - 青空文庫データセットを読み込み全文検索に対応した検索アプリ
- duckdb-parquet.ipynb
    - いろいろコードサンプル

# ダック文庫アプリの動かし方

## データソース
[Kaggle: Aozora Bunko (青空文庫) Japanese Text Corpus](https://www.kaggle.com/datasets/ryancahildebrandt/azbcorpus)

### 注意
小説本文が含まれたcsvは開けない (csvフォーマットになってない)

## duckdbデータベースファイルが開けない問題
上記ページで公開されている`aozora_corpus.db`はv8で作成されており、最新版のduckdbで開けないのでコンバートする

1. 旧バージョンの実行ファイルをダウンロードする [GitHub/v0.8.1](https://github.com/duckdb/duckdb/releases/tag/v0.8.1)

2. 旧バージョンで`.db`ファイルを読み込む  
例: `duckdb81.exe aozora_corpus.db`

3. parquet方式にエクスポート

```sql
COPY (SELECT * FROM accents) TO 'accents.parquet' (FORMAT parquet);
COPY (SELECT * FROM difficulty) TO 'difficulty.parquet' (FORMAT parquet);
COPY (SELECT * FROM genres) TO 'genres.parquet' (FORMAT parquet);
COPY (SELECT * FROM notes) TO 'notes.parquet' (FORMAT parquet);
COPY (SELECT * FROM vocab) TO 'vocab.parquet' (FORMAT parquet);
COPY (SELECT * FROM authors) TO 'authors.parquet' (FORMAT parquet);
COPY (SELECT * FROM furigana) TO 'furigana.parquet' (FORMAT parquet);
COPY (SELECT * FROM headers) TO 'headers.parquet' (FORMAT parquet);
COPY (SELECT * FROM texts) TO 'texts.parquet' (FORMAT parquet);
COPY (SELECT * FROM works) TO 'works.parquet' (FORMAT parquet);
```

4. 新しいバージョンのduckdbを起動し、書き出したファイルを読み込み

`duckdb aozora_corpus_new.db`


```sql
CREATE SCHEMA aozora;

CREATE OR REPLACE TABLE aozora.accents AS SELECT * FROM 'accents.parquet';
CREATE OR REPLACE TABLE aozora.authors AS SELECT * FROM 'authors.parquet';
CREATE OR REPLACE TABLE aozora.difficulty AS SELECT * FROM 'difficulty.parquet';
CREATE OR REPLACE TABLE aozora.furigana AS SELECT * FROM 'furigana.parquet';
CREATE OR REPLACE TABLE aozora.genres AS SELECT * FROM 'genres.parquet';
CREATE OR REPLACE TABLE aozora.headers AS SELECT * FROM 'headers.parquet';
CREATE OR REPLACE TABLE aozora.notes AS SELECT * FROM 'notes.parquet';
CREATE OR REPLACE TABLE aozora.texts AS SELECT * FROM 'texts.parquet';
CREATE OR REPLACE TABLE aozora.vocab AS SELECT * FROM 'vocab.parquet';
CREATE OR REPLACE TABLE aozora.works AS SELECT * FROM 'works.parquet';

CREATE INDEX authors_id_idx ON aozora.authors (人物ID);
CREATE INDEX texts_id_idx ON aozora.works (作品ID);
CREATE INDEX works_id_idx ON aozora.works (作品ID);
```

5. 全文検索用カラムを追加

本文データを形態素解析して単語ごとにスペース区切りを入れる
[参考1](https://voluntas.ghost.io/duckdb-japanese-full-text-search/)
[参考2](https://dev.classmethod.jp/articles/lindera-python-japanese-tokenization-postgresql-fulltext-search/)

まず`uv sync`を実行してPython実行環境を作成し、以下のコードを実行する

例: Pythonコードを適当なファイルに保存して`uv run fts.py`

```py
import duckdb
from lindera_py import Segmenter, Tokenizer, load_dictionary


dictionary = load_dictionary("ipadic")
segmenter = Segmenter("normal", dictionary)
tokenizer = Tokenizer(segmenter)

aozora = duckdb.connect(database='aozora_corpus_new.db')

def ja_tokens(text: str) -> str:
    return " ".join(t.text for t in tokenizer.tokenize(text))

aozora.create_function("ja_tokens", ja_tokens)


def main():
    aozora.sql("ALTER TABLE aozora.texts ADD COLUMN IF NOT EXISTS 本文_t TEXT;")
    aozora.sql("""
        UPDATE aozora.texts
        SET 本文_t = ja_tokens(本文)
        WHERE 本文_t IS NULL;
        COPY (SELECT * FROM aozora.texts) TO 'texts.parquet' (FORMAT parquet);
    """)

if __name__ == "__main__":
    main()
```

6. 全文検索用インデックスを作成

```sql
install fts;
load fts;

PRAGMA create_fts_index(
    'aozora.texts',
    '作品ID',
    '本文_t',

    stemmer = 'none',
    stopwords = 'none',
    ignore = '',
    lower = false,
    strip_accents = false
);
```

7. データベースが用意できたらアプリを起動

```sh
uv run streamlit run duck-bunko.py
```