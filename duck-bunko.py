# SPDX-License-Identifier: Apache-2.0
from pandas import DataFrame
import streamlit as st
from streamlit_searchbox import st_searchbox
import duckdb
from lindera_py import Segmenter, Tokenizer, load_dictionary
from typing import cast

foreigner_pattern = '[a-zA-ZＡ-Ｚ.ァ-ヴー・]+'

def init():
    st.set_page_config(layout="wide")
    st.title("ダック文庫")
    global aozora, tokenizer
    aozora = duckdb.connect("aozora_corpus_new.db", read_only=False)
    aozora.install_extension('fts')
    aozora.load_extension('fts')

    dictionary = load_dictionary("ipadic")
    segmenter = Segmenter("normal", dictionary)
    tokenizer = Tokenizer(segmenter)

def ja_tokens(text: str) -> str:
    return " ".join(t.text for t in tokenizer.tokenize(text))

def search_author(name: str = "") -> list[str]:
    if not name:
        return []
    
    query = """
    SELECT
        CASE
            WHEN 著者 ~ '{foreigner_pattern}' THEN 著者
            ELSE 姓 || ' ' || 名
        END AS author
    FROM
        aozora.authors
    WHERE
        姓 || 名 = $name OR
        author LIKE '%' || $name || '%' OR
        姓 LIKE $name || '%' OR
        名 LIKE $name || '%'
    ORDER BY
        author
    """

    return [
        v[0]
        for v in aozora.execute(query, {"name": name}).fetchall()
    ]

def search_text(query: str) -> list[str]:
    if not query:
        return []

    sql = """
        SELECT
            作品ID,
            fts_aozora_texts.match_bm25(作品ID, $query) AS score
        FROM
            aozora.texts
        WHERE
            score IS NOT NULL
        ORDER BY
            score DESC
        LIMIT 100
    """

    return aozora.execute(sql, {"query": ja_tokens(query)}).fetchall()

@st.cache_data
def fetch_text(work_id: str = "") -> list[str]:
    if not work_id and st.session_state.get("work_id"):
        work_id = st.session_state["work_id"]
    result = aozora.execute(
        """
        SELECT
            作品名,本文
        FROM aozora.texts
        JOIN aozora.works USING (作品ID)
        WHERE
            texts.作品ID = $work
        """,
        {"work": work_id}
    ).fetchone()
    return cast(list[str], [result]) if result else ["作品が見つかりません"]

@st.cache_data
def get_meta_table(params: dict) -> DataFrame:
    return aozora.execute(
        f"""
            FROM
                aozora.texts AS t
                {"JOIN (FROM unnest( $search )) AS s(v) ON t.作品ID = s.v.作品ID" if params.get("search") else ""}
                JOIN aozora.works AS w USING (作品ID)
                JOIN aozora.authors AS a USING (人物ID)
            SELECT
                t.作品ID AS id,
                any_value(w.作品名) AS title,
                any_value(w.底本初版発行年1) AS pubdate,
                any_value(t.本文字数::INT32) AS len,
                list(
                    CASE
                        WHEN a.著者 ~ '{foreigner_pattern}' THEN a.著者
                        ELSE a.姓 || ' ' || a.名
                    END) AS author,
            GROUP BY ALL
            {"""
            HAVING
                list_reduce(author, lambda acc, x: acc || x) LIKE '%' || $name || '%'
            """ if params.get("name", None) else ""}
            ORDER BY
            {"any_value(s.v.score) DESC" if params.get("search") else "any_value(w.公開日::DATE) DESC"}
            {"LIMIT 100" if not params.get("name") else ""}
            """, params).fetch_df()

def main():
    aozora.install_extension("fts")
    aozora.load_extension("fts")

    text_box = st.columns(2)[0]
    with text_box:
        text_result = st.text_input(label="Search Text",
                                    key="text_search",
                                    placeholder="Enter text query")

    author_box, work_search = st.columns(2)
    with author_box:
        name = st_searchbox(search_author,
                            label="Search Author",
                            key="author_search",
                             placeholder="Enter author name")

    with work_search:
        book_text = st_searchbox(
            fetch_text,
            label="Search 作品ID",
            key="work_search",
            placeholder="Enter 作品ID",
        )

    params = {}
    if name:
        params["name"] = name
    if text_result:
        params["search"] = [{"作品ID": p[0], "score": p[1]} for p in search_text(text_result)]

    st.dataframe(
        get_meta_table(params)
    )


    st.markdown(
f"""
{book_text}
""" if book_text else
"""
### 作品IDを入力して、作品の本文を表示します。
""")

if __name__ == "__main__":
    init()
    main()