import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC_DIR))

from semantic_blog_search.searcher import SearchService, _rerank_hybrid


class FakeEmbedder:
    def encode(self, texts):
        return [[0.1, 0.2, 0.3] for _ in texts]


class FakeStore:
    def search_candidates(self, query_vector, limit):
        return [
            {
                "title": "Segment Tree",
                "url": "/posts/segment-tree",
                "score": 0.8,
                "snippet": "old snippet",
                "source_file": "segment-tree.md",
                "text": "文章标题：Segment Tree\n标签：data structure\n正文：body before pushdown and after.",
                "tags": ["data structure"],
            }
        ]


def test_hybrid_rerank_boosts_exact_keyword_match():
    candidates = [
        {
            "title": "线段树懒标记",
            "url": "/posts/segment-tree",
            "score": 0.81,
            "snippet": "区间修改需要 pushdown。",
            "source_file": "segment-tree.md",
            "text": "标题：线段树懒标记\n正文：区间修改需要 pushdown。",
            "tags": ["线段树"],
        },
        {
            "title": "并查集",
            "url": "/posts/dsu",
            "score": 0.80,
            "snippet": "按秩合并可以减少树高。",
            "source_file": "dsu.md",
            "text": "标题：并查集\n标签：数据结构\n正文：按秩合并可以减少树高。",
            "tags": ["数据结构", "并查集"],
        },
    ]

    results = _rerank_hybrid(
        query="按秩合并",
        candidates=candidates,
        search_config={"hybrid_keyword_weight": 0.25},
    )

    assert results[0]["title"] == "并查集"
    assert results[0]["score"] > results[1]["score"]


def test_hybrid_rerank_keeps_api_shape():
    candidates = [
        {
            "title": "并查集",
            "url": "/posts/dsu",
            "score": 0.8,
            "snippet": "按秩合并可以减少树高。",
            "source_file": "dsu.md",
            "text": "按秩合并可以减少树高。",
            "tags": ["并查集"],
            "chunk_id": "internal",
        }
    ]

    results = _rerank_hybrid("按秩合并", candidates, {})

    assert set(results[0]) == {"title", "url", "score", "snippet", "source_file"}


def test_hybrid_rerank_builds_query_aware_clean_snippet():
    candidates = [
        {
            "title": "Segment Tree",
            "url": "/posts/segment-tree",
            "score": 0.8,
            "snippet": "old snippet",
            "source_file": "segment-tree.md",
            "text": (
                "文章标题：Segment Tree\n"
                "标签：data structure\n"
                "小节路径：Segment Tree > Lazy Tag\n"
                "正文："
                + "unrelated intro " * 20
                + "query operations need pushdown before visiting children."
            ),
            "tags": ["data structure"],
        }
    ]

    results = _rerank_hybrid("pushdown", candidates, {})
    snippet = results[0]["snippet"]

    assert "pushdown" in snippet
    assert "文章标题：" not in snippet
    assert "标签：" not in snippet
    assert "小节路径：" not in snippet
    assert "正文：" not in snippet


def test_hybrid_rerank_snippet_falls_back_to_body_start_without_match():
    candidates = [
        {
            "title": "Segment Tree",
            "url": "/posts/segment-tree",
            "score": 0.8,
            "snippet": "old snippet",
            "source_file": "segment-tree.md",
            "text": "文章标题：Segment Tree\n标签：data structure\n正文：body starts here. more content.",
            "tags": ["data structure"],
        }
    ]

    results = _rerank_hybrid("missing term", candidates, {})

    assert results[0]["snippet"].startswith("body starts here")


def test_search_service_uses_query_aware_snippet_without_hybrid_search():
    service = SearchService.__new__(SearchService)
    service.config = {"search": {"hybrid_enabled": False, "top_k": 1}}
    service.embedder = FakeEmbedder()
    service.store = FakeStore()

    results = service.search("pushdown")

    assert "pushdown" in results[0]["snippet"]
    assert "文章标题：" not in results[0]["snippet"]


def test_hybrid_rerank_boosts_heading_path_match():
    candidates = [
        {
            "title": "数据结构",
            "url": "/posts/data-structure",
            "score": 0.82,
            "snippet": "这里记录一道题。",
            "source_file": "data.md",
            "text": "这里记录一道题。",
            "tags": ["数据结构"],
            "heading_path": "数据结构 > 并查集 > 家谱",
        },
        {
            "title": "图论",
            "url": "/posts/graph",
            "score": 0.83,
            "snippet": "这里记录另一道题。",
            "source_file": "graph.md",
            "text": "这里记录另一道题。",
            "tags": ["图论"],
            "heading_path": "图论 > 最短路 > 模板",
        },
    ]

    results = _rerank_hybrid(
        query="家谱",
        candidates=candidates,
        search_config={"hybrid_keyword_weight": 0.25},
    )

    assert results[0]["title"] == "数据结构"
