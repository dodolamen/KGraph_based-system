import json, re, os, logging

logger = logging.getLogger(__name__)

class QA:

    def __init__(self, driver=None):
        with open("graph.json", encoding="utf-8") as f:
            self.kg = json.load(f)
        self._driver = driver

    def find_entity(self, name):
        for e in self.kg["entities"]:
            if e["name"].lower() == name.lower():
                return e
        return None

    def _search_neo4j(self, keyword):
        """Search Neo4j for entities matching keyword (substring match)."""
        if self._driver is None:
            return []
        try:
            with self._driver.session() as s:
                q = (
                    "MATCH (n) "
                    "WHERE toLower(coalesce(n.name, n.text, '')) CONTAINS $kw "
                    "RETURN coalesce(n.name, n.text, elementId(n)) AS name, "
                    "       head(labels(n)) AS type "
                    "ORDER BY name LIMIT 20"
                )
                return [
                    {"name": r.get("name"), "type": r.get("type") or ""}
                    for r in s.run(q, kw=keyword.lower())
                ]
        except Exception as e:
            logger.warning(f"Neo4j QA search failed: {e}")
            return []

    def answer(self, q):
        # Try exact match in graph.json
        words = re.findall(r"[a-zA-Z0-9_/]+", q.lower())
        words += [w1 + "_" + w2 for w1 in words for w2 in words if w1 != w2]

        for w in words:
            ent = self.find_entity(w)
            if ent:
                return f"{ent['name']} (类型: {ent['type']}) [graph.json]"

        # Try Neo4j substring search
        neo_results = self._search_neo4j(q.strip())
        if neo_results:
            lines = [f"- {r['name']} [{r['type']}]" for r in neo_results[:10]]
            return "**Neo4j 匹配结果:**\n" + "\n".join(lines)

        # List all if "list" in query
        if "list" in q.lower():
            return ", ".join(e["name"] for e in self.kg["entities"][:30])

        return "未识别问题 — 请尝试更具体的关键词，如 Cu、Al、eam 等"
