# ============================================================
# Neo4j Repository — single point for all graph DB access
# ============================================================
from typing import Any, Dict, List, Optional
import logging

from neo4j import GraphDatabase, basic_auth
from neo4j.exceptions import ServiceUnavailable, AuthError

from ..config.settings import get_settings

logger = logging.getLogger(__name__)


class Neo4jRepository:
    """Unified Neo4j data access layer.

    All graph database operations flow through this class.
    Eliminates duplicated connection logic across the project.
    """

    def __init__(self, uri: Optional[str] = None, user: Optional[str] = None, password: Optional[str] = None):
        settings = get_settings()
        self._uri = uri or settings.neo4j_uri
        self._user = user or settings.neo4j_user
        self._password = password or settings.neo4j_password
        self._driver: Optional[GraphDatabase.driver] = None

    # ── Connection management ──────────────────────────────

    @property
    def driver(self):
        # 懒加载驱动，第一次访问时创建连接池，之后复用
        if self._driver is None:
            self._driver = GraphDatabase.driver(
                self._uri,
                auth=(self._user, self._password)
            )
        return self._driver

    def close(self):
        if self._driver:
            self._driver.close()
            self._driver = None

    def verify_connectivity(self) -> bool:
        try:
            self.driver.verify_connectivity()
            return True
        except (ServiceUnavailable, AuthError) as e:
            logger.warning(f"Neo4j connectivity check failed: {e}")
            return False

    # ── Node operations ────────────────────────────────────
    # 基础节点查询方法，支持按标签、模块过滤，以及中心节点扩展查询
    def get_nodes(self, label: str, limit: int = 100) -> List[Dict[str, Any]]:
        query = f"MATCH (n:`{label}`) RETURN n LIMIT $limit"
        with self.driver.session() as session:
            result = session.run(query, limit=limit)
            return [dict(record["n"]) for record in result]

    def get_nodes_by_module(self, module_name: str, limit: int = 500) -> List[Dict[str, Any]]:
        query = """
            MATCH (n)
            WHERE n.belongs_to_module = $module
            RETURN n LIMIT $limit
        """
        with self.driver.session() as session:
            result = session.run(query, module=module_name, limit=limit)
            return [dict(record["n"]) for record in result]
    # 中心节点扩展查询，返回中心节点及其邻居节点，支持指定深度和结果限制
    def get_center_node_expansion(self, label: str, text: str, depth: int = 2, limit: int = 300) -> List[Dict[str, Any]]:
        query = f"""
            MATCH path = (center:`{label}` {{text: $text}})-[*1..{depth}]-(neighbor)
            RETURN path LIMIT $limit
        """
        with self.driver.session() as session:
            result = session.run(query, text=text, limit=limit)
            return [dict(record) for record in result]

    # ── Relation queries ───────────────────────────────────
    # 关系查询，支持 subject /predicate/object 模糊搜索
    def query_relations(
        self,
        subject: Optional[str] = None,
        predicate: Optional[str] = None,
        obj: Optional[str] = None,
        limit: int = 500
    ) -> List[Dict[str, Any]]:
        conditions = []
        params = {}
        if subject:
            conditions.append("toLower(s.text) CONTAINS toLower($subject)")
            params["subject"] = subject
        if predicate:
            conditions.append("toLower(type(r)) CONTAINS toLower($predicate)")
            params["predicate"] = predicate
        if obj:
            conditions.append("toLower(o.text) CONTAINS toLower($obj)")
            params["obj"] = obj

        where_clause = " AND ".join(conditions) if conditions else "true"
        query = f"""
            MATCH (s)-[r]->(o)
            WHERE {where_clause}
            RETURN s.text AS subject, type(r) AS predicate, o.text AS object
            LIMIT $limit
        """
        params["limit"] = limit
        with self.driver.session() as session:
            result = session.run(query, **params)
            return [dict(record) for record in result]

    # ── Rule / Step queries ────────────────────────────────
    # 根据系综查询规则，返回规则节点列表
    def get_rules_by_ensemble(self, ensemble: str) -> List[Dict[str, Any]]:
        query = """
            MATCH (r:Rule)-[:HAS_ENSEMBLE]->(e:Ensemble {text: $ensemble})
            RETURN r
        """
        with self.driver.session() as session:
            result = session.run(query, ensemble=ensemble.lower())
            return [dict(record["r"]) for record in result]

    # 根据材料查询势函数，返回势函数节点列表
    def get_potentials_by_material(self, material: str) -> List[Dict[str, Any]]:
        query = """
            MATCH (m:Material {text: $material})-[:USES_POTENTIAL]->(p:Potential)
            RETURN p
        """
        with self.driver.session() as session:
            result = session.run(query, material=material.lower())
            return [dict(record["p"]) for record in result]
    # 根据规则名查步骤模板
    def get_step_templates(self, rule_name: str) -> List[Dict[str, Any]]:
        query = """
            MATCH (r:Rule {text: $rule})-[:HAS_STEP]->(s:StepTemplate)
            RETURN s
            ORDER BY s.order
        """
        with self.driver.session() as session:
            result = session.run(query, rule=rule_name)
            return [dict(record["s"]) for record in result]

    # ── Statistics ─────────────────────────────────────────

    def count_nodes(self, label: Optional[str] = None) -> int:
        if label:
            query = f"MATCH (n:`{label}`) RETURN count(n) AS cnt"
        else:
            query = "MATCH (n) RETURN count(n) AS cnt"
        with self.driver.session() as session:
            result = session.run(query)
            return result.single()["cnt"]

    def count_relations(self) -> int:
        with self.driver.session() as session:
            result = session.run("MATCH ()-[r]->() RETURN count(r) AS cnt")
            return result.single()["cnt"]
    # 各类节点数量统计
    def get_label_distribution(self) -> Dict[str, int]:
        query = """
            MATCH (n)
            RETURN labels(n)[0] AS label, count(n) AS cnt
            ORDER BY cnt DESC
        """
        with self.driver.session() as session:
            result = session.run(query)
            return {record["label"]: record["cnt"] for record in result}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
