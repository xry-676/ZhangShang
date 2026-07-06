from __future__ import annotations

import os
from typing import Iterable

from dotenv import load_dotenv
from pymilvus import DataType, Function, FunctionType, MilvusClient


load_dotenv()


def required_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"缺少环境变量: {name}")
    return value


def create_client() -> MilvusClient:
    return MilvusClient(
        uri=required_env("ZILLIZ_URI"),
        token=required_env("ZILLIZ_TOKEN"),
    )


def embedding_dim() -> int:
    return int(os.getenv("ZILLIZ_EMBEDDING_DIM", "1536"))


def create_url_registry(client: MilvusClient) -> None:
    name = "gaokao_url_registry"
    if client.has_collection(name):
        print(f"{name} 已存在，跳过创建。")
        return

    schema = client.create_schema(
        auto_id=False,
        enable_dynamic_field=False,
        description="掌上高考 URL 链接库与增量同步入口",
    )
    schema.add_field("url_id", DataType.VARCHAR, is_primary=True, max_length=128)
    schema.add_field("school_id", DataType.INT64)
    schema.add_field("school_name", DataType.VARCHAR, max_length=128)
    schema.add_field("source_name", DataType.VARCHAR, max_length=64)
    schema.add_field("page_type", DataType.VARCHAR, max_length=64)
    schema.add_field("source_kind", DataType.VARCHAR, max_length=32)
    schema.add_field("url", DataType.VARCHAR, max_length=1024)
    schema.add_field("http_method", DataType.VARCHAR, max_length=16)
    schema.add_field("request_params_json", DataType.JSON)
    schema.add_field("request_body_json", DataType.JSON)
    schema.add_field("request_headers_json", DataType.JSON)
    schema.add_field("content_format", DataType.VARCHAR, max_length=32)
    schema.add_field("province_id", DataType.INT64, nullable=True)
    schema.add_field("province_name", DataType.VARCHAR, max_length=64, nullable=True)
    schema.add_field("year", DataType.INT64, nullable=True)
    schema.add_field("subject_type_id", DataType.INT64, nullable=True)
    schema.add_field("subject_type_name", DataType.VARCHAR, max_length=64, nullable=True)
    schema.add_field("batch_id", DataType.INT64, nullable=True)
    schema.add_field("batch_name", DataType.VARCHAR, max_length=64, nullable=True)
    schema.add_field("special_group", DataType.VARCHAR, max_length=128, nullable=True)
    schema.add_field("dict_name", DataType.VARCHAR, max_length=128, nullable=True)
    schema.add_field("status", DataType.VARCHAR, max_length=32)
    schema.add_field("priority", DataType.INT64)
    schema.add_field("last_seen_at", DataType.VARCHAR, max_length=64, nullable=True)
    schema.add_field("last_synced_at", DataType.VARCHAR, max_length=64, nullable=True)
    schema.add_field("notes", DataType.VARCHAR, max_length=2048, nullable=True)
    schema.add_field("search_text", DataType.VARCHAR, max_length=8192, enable_analyzer=True)
    schema.add_field("sparse_vector", DataType.SPARSE_FLOAT_VECTOR)
    schema.add_function(
        Function(
            name="url_registry_bm25",
            function_type=FunctionType.BM25,
            input_field_names=["search_text"],
            output_field_names=["sparse_vector"],
        )
    )

    index_params = client.prepare_index_params()
    index_params.add_index("sparse_vector", index_type="AUTOINDEX", metric_type="BM25")

    client.create_collection(
        collection_name=name,
        schema=schema,
        index_params=index_params,
    )
    print(f"{name} 创建完成。")


def create_admission_fact(client: MilvusClient) -> None:
    name = "gaokao_admission_fact"
    if client.has_collection(name):
        print(f"{name} 已存在，跳过创建。")
        return

    dim = embedding_dim()
    schema = client.create_schema(
        auto_id=False,
        enable_dynamic_field=False,
        description="掌上高考结构化招生事实表",
    )
    schema.add_field("fact_id", DataType.VARCHAR, is_primary=True, max_length=128)
    schema.add_field("document_id", DataType.VARCHAR, max_length=128)
    schema.add_field("school_id", DataType.INT64)
    schema.add_field("school_name", DataType.VARCHAR, max_length=128)
    schema.add_field("record_type", DataType.VARCHAR, max_length=32)
    schema.add_field("province_id", DataType.INT64, nullable=True)
    schema.add_field("province_name", DataType.VARCHAR, max_length=64, nullable=True)
    schema.add_field("year", DataType.INT64, nullable=True)
    schema.add_field("subject_type_id", DataType.INT64, nullable=True)
    schema.add_field("subject_type_name", DataType.VARCHAR, max_length=64, nullable=True)
    schema.add_field("batch_id", DataType.INT64, nullable=True)
    schema.add_field("batch_name", DataType.VARCHAR, max_length=64, nullable=True)
    schema.add_field("admission_type", DataType.VARCHAR, max_length=64, nullable=True)
    schema.add_field("score_group_name", DataType.VARCHAR, max_length=128, nullable=True)
    schema.add_field("subject_requirement", DataType.VARCHAR, max_length=512, nullable=True)
    schema.add_field("major_name", DataType.VARCHAR, max_length=256, nullable=True)
    schema.add_field("major_remark", DataType.VARCHAR, max_length=4096, nullable=True)
    schema.add_field("min_score", DataType.INT64, nullable=True)
    schema.add_field("average_score", DataType.INT64, nullable=True)
    schema.add_field("min_rank", DataType.INT64, nullable=True)
    schema.add_field("line_diff", DataType.INT64, nullable=True)
    schema.add_field("recruit_count", DataType.INT64, nullable=True)
    schema.add_field("admit_count", DataType.INT64, nullable=True)
    schema.add_field("plan_count", DataType.INT64, nullable=True)
    schema.add_field("tuition", DataType.VARCHAR, max_length=128, nullable=True)
    schema.add_field("study_years", DataType.VARCHAR, max_length=64, nullable=True)
    schema.add_field("campus_name", DataType.VARCHAR, max_length=128, nullable=True)
    schema.add_field("special_group", DataType.VARCHAR, max_length=128, nullable=True)
    schema.add_field("school_special_id", DataType.INT64, nullable=True)
    schema.add_field("school_special_status", DataType.INT64, nullable=True)
    schema.add_field("source_uri", DataType.VARCHAR, max_length=128, nullable=True)
    schema.add_field("ext_json", DataType.JSON, nullable=True)
    schema.add_field("search_text", DataType.VARCHAR, max_length=8192, enable_analyzer=True)
    schema.add_field("dense_vector", DataType.FLOAT_VECTOR, dim=dim)
    schema.add_field("sparse_vector", DataType.SPARSE_FLOAT_VECTOR)
    schema.add_function(
        Function(
            name="admission_fact_bm25",
            function_type=FunctionType.BM25,
            input_field_names=["search_text"],
            output_field_names=["sparse_vector"],
        )
    )

    index_params = client.prepare_index_params()
    index_params.add_index("dense_vector", index_type="AUTOINDEX", metric_type="COSINE")
    index_params.add_index("sparse_vector", index_type="AUTOINDEX", metric_type="BM25")

    client.create_collection(
        collection_name=name,
        schema=schema,
        index_params=index_params,
    )
    print(f"{name} 创建完成。")


def create_knowledge_chunk(client: MilvusClient) -> None:
    name = "gaokao_knowledge_chunk"
    if client.has_collection(name):
        print(f"{name} 已存在，跳过创建。")
        return

    dim = embedding_dim()
    schema = client.create_schema(
        auto_id=False,
        enable_dynamic_field=False,
        description="掌上高考问答检索切块表",
    )
    schema.add_field("chunk_id", DataType.VARCHAR, is_primary=True, max_length=128)
    schema.add_field("parent_type", DataType.VARCHAR, max_length=32)
    schema.add_field("parent_id", DataType.VARCHAR, max_length=128)
    schema.add_field("document_id", DataType.VARCHAR, max_length=128)
    schema.add_field("school_id", DataType.INT64)
    schema.add_field("school_name", DataType.VARCHAR, max_length=128)
    schema.add_field("record_type", DataType.VARCHAR, max_length=32, nullable=True)
    schema.add_field("page_type", DataType.VARCHAR, max_length=64, nullable=True)
    schema.add_field("doc_type", DataType.VARCHAR, max_length=64, nullable=True)
    schema.add_field("province_id", DataType.INT64, nullable=True)
    schema.add_field("province_name", DataType.VARCHAR, max_length=64, nullable=True)
    schema.add_field("year", DataType.INT64, nullable=True)
    schema.add_field("subject_type_id", DataType.INT64, nullable=True)
    schema.add_field("batch_id", DataType.INT64, nullable=True)
    schema.add_field("batch_name", DataType.VARCHAR, max_length=64, nullable=True)
    schema.add_field("major_name", DataType.VARCHAR, max_length=256, nullable=True)
    schema.add_field("score_group_name", DataType.VARCHAR, max_length=128, nullable=True)
    schema.add_field("chunk_index", DataType.INT64)
    schema.add_field("chunk_text", DataType.VARCHAR, max_length=8192, enable_analyzer=True)
    schema.add_field("chunk_summary", DataType.VARCHAR, max_length=2048, nullable=True)
    schema.add_field("token_count", DataType.INT64, nullable=True)
    schema.add_field("content_sha256", DataType.VARCHAR, max_length=128, nullable=True)
    schema.add_field("source_url", DataType.VARCHAR, max_length=1024, nullable=True)
    schema.add_field("source_uri", DataType.VARCHAR, max_length=128, nullable=True)
    schema.add_field("dense_vector", DataType.FLOAT_VECTOR, dim=dim)
    schema.add_field("sparse_vector", DataType.SPARSE_FLOAT_VECTOR)
    schema.add_function(
        Function(
            name="knowledge_chunk_bm25",
            function_type=FunctionType.BM25,
            input_field_names=["chunk_text"],
            output_field_names=["sparse_vector"],
        )
    )

    index_params = client.prepare_index_params()
    index_params.add_index("dense_vector", index_type="AUTOINDEX", metric_type="COSINE")
    index_params.add_index("sparse_vector", index_type="AUTOINDEX", metric_type="BM25")

    client.create_collection(
        collection_name=name,
        schema=schema,
        index_params=index_params,
    )
    print(f"{name} 创建完成。")


def describe_collections(client: MilvusClient, names: Iterable[str]) -> None:
    print("\n当前 Collection 状态：")
    for name in names:
        info = client.describe_collection(name)
        print(f"- {name}: {info['collection_name']}")


def main() -> None:
    client = create_client()
    target_names = [
        "gaokao_url_registry",
        "gaokao_admission_fact",
        "gaokao_knowledge_chunk",
    ]
    create_url_registry(client)
    create_admission_fact(client)
    create_knowledge_chunk(client)
    describe_collections(client, target_names)


if __name__ == "__main__":
    main()
