import httpx

class GitHubClient:
    def __init__(self, token=""):
        self.headers = {"Accept": "application/vnd.github+json"}
        if token:
            self.headers["Authorization"] = f"Bearer {token}"

    async def search_repositories(self, query):
        params = {"q": f"{query} in:name,description,readme", "sort": "stars", "order": "desc", "per_page": 8}
        async with httpx.AsyncClient(timeout=25, headers=self.headers) as c:
            r = await c.get("https://api.github.com/search/repositories", params=params)
            r.raise_for_status()
            return r.json().get("items", [])

    async def inspect_repository(self, full_name):
        async with httpx.AsyncClient(timeout=30, headers=self.headers) as c:
            r = await c.get(f"https://api.github.com/repos/{full_name}")
            r.raise_for_status()
            repo = r.json()
            lang = await c.get(f"https://api.github.com/repos/{full_name}/languages")
            lang.raise_for_status()
            tree = await c.get(f"https://api.github.com/repos/{full_name}/git/trees/{repo['default_branch']}?recursive=1")
            tree.raise_for_status()
            paths = [x["path"] for x in tree.json().get("tree", []) if x.get("type") == "blob"]
            readme = await c.get(f"https://api.github.com/repos/{full_name}/readme", headers={**self.headers, "Accept":"application/vnd.github.raw"})
            readme_text = readme.text[:5000] if readme.status_code == 200 else "غير متوفر"
        return (
            f"المستودع: {repo['full_name']}\\n"
            f"الوصف: {repo.get('description') or 'بدون وصف'}\\n"
            f"اللغة الأساسية: {repo.get('language') or 'غير محددة'}\\n"
            f"اللغات: {', '.join((awaitable_lang(lang.json())))}\\n"
            f"النجوم: {repo.get('stargazers_count',0)}\\n"
            f"آخر تحديث: {repo.get('updated_at')}\\n"
            f"الرابط: {repo.get('html_url')}\\n\\n"
            f"هيكل الملفات (أول 100):\\n" + "\\n".join(paths[:100]) +
            f"\\n\\nREADME:\\n{readme_text}"
        )

def awaitable_lang(d):
    return [f"{k}: {v} bytes" for k,v in sorted(d.items(), key=lambda z:-z[1])]
