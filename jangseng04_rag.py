#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
jangseng04_rag.py
Expert-Twin RAG (Retrieval-Augmented Generation) 시스템
- 26년 차 시니어 매매 철학 및 과거 일지(Lessons Learned)를 벡터화하여 검색 (NumPy + LiteLLM 기반).
"""
import os
import json
import math
import requests
import time
import re
from collections import Counter

class LocalTextEmbedder:
    """순수 Python/Numpy 기반의 경량화된 로컬 임베딩(TF-IDF) 모델.
    pymilvus나 PyTorch 등 무거운 라이브러리(32-bit 불가)를 완전히 대체합니다."""
    def __init__(self):
        self.vocab = {}
        self.idf = {}
        
    def tokenize(self, text):
        return re.findall(r'\w+', text.lower())
        
    def fit(self, documents):
        df = {}
        for doc in documents:
            words = set(self.tokenize(doc))
            for w in words:
                df[w] = df.get(w, 0) + 1
        
        N = len(documents)
        self.idf = {w: math.log(N / (count + 1)) + 1 for w, count in df.items()}
        self.vocab = {w: i for i, w in enumerate(self.idf.keys())}
        
    def get_embedding(self, text):
        if not self.vocab:
            return []
        words = self.tokenize(text)
        vec = [0.0] * len(self.vocab)
        tf = Counter(words)
        for w, count in tf.items():
            if w in self.vocab:
                vec[self.vocab[w]] = count * self.idf[w]
        return vec

class ExpertTwinRAG:
    def __init__(self, db_path="./expert_twin_db.json"):
        self.db_path = db_path
        self.documents = []
        self.embeddings = []
        self.embedder = LocalTextEmbedder()
        self.load_db()
        
    def load_db(self):
        if os.path.exists(self.db_path):
            try:
                with open(self.db_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.documents = data.get("documents", [])
                    self.embedder.vocab = data.get("vocab", {})
                    self.embedder.idf = data.get("idf", {})
                    self.embeddings = data.get("embeddings", [])
            except:
                pass

    def save_db(self):
        with open(self.db_path, "w", encoding="utf-8") as f:
            json.dump({
                "documents": self.documents,
                "embeddings": self.embeddings,
                "vocab": self.embedder.vocab,
                "idf": self.embedder.idf
            }, f)

    def get_embedding(self, text: str):
        # OpenAI 대신 순수 로컬 모델(TF-IDF) 사용 -> 401 에러 원천 차단
        return self.embedder.get_embedding(text)

    def embed_document(self, content: str):
        # 문서 추가 로직은 rebuild_index()를 사용하므로 여기서는 저장만 함
        self.documents.append(content)
        
    def rebuild_index(self):
        # 모든 문서에 대해 단어 사전(Vocabulary) 구축 후 벡터화
        self.embedder.fit(self.documents)
        self.embeddings = [self.embedder.get_embedding(doc) for doc in self.documents]
        self.save_db()
        
    def retrieve_context(self, query: str, n_results: int = 2) -> str:
        if not self.documents:
            return ""
            
        q_emb = self.get_embedding(query)
        
        # Pure Python Cosine Similarity
        def cosine_sim(v1, v2):
            dot = sum(a * b for a, b in zip(v1, v2))
            mag1 = math.sqrt(sum(a * a for a in v1))
            mag2 = math.sqrt(sum(b * b for b in v2))
            if mag1 * mag2 == 0: return 0
            return dot / (mag1 * mag2)
            
        similarities = [cosine_sim(q_emb, db_emb) for db_emb in self.embeddings]
        
        # Get top indices
        top_indices = sorted(range(len(similarities)), key=lambda i: similarities[i], reverse=True)[:n_results]
        
        context = "\n\n[과거 매매일지 및 철학 RAG 검색 결과]\n"
        for i, idx in enumerate(top_indices):
            context += f"- 참고 {i+1}: {self.documents[idx]}\n"
        return context

    def load_markdown_file(self, filepath: str):
        """마크다운 파일을 단락별로 쪼개어 임베딩"""
        if not os.path.exists(filepath):
            return
            
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
            
        sections = content.split("## ")
        for section in sections:
            if len(section.strip()) < 10:
                continue
            self.embed_document(f"## {section}")
            
        # 모든 문서가 추가된 후 일괄 인덱싱
        self.rebuild_index()

if __name__ == "__main__":
    import yaml
    with open("config.yaml", "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
        os.environ["OPENAI_API_KEY"] = cfg.get("llm", {}).get("api_key", "")
    
    rag = ExpertTwinRAG()
    # Reset
    rag.documents = []
    rag.embeddings = []
    rag.load_markdown_file("lessons-learned.md")
    rag.load_markdown_file("ARCHITECTURE.md")
    print(f"✅ RAG 초기화 완료 (현재 지식 갯수: {len(rag.documents)})")
