import re
import httpx

API = "https://api.github.com"


class GitHubError(Exception):
    pass


class GitHubClient:
    def __init__(self, token=""):
        self.headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            self.headers["Authorization"] = f"Bearer {token}"

    @staticmethod
    def repo_name(value):
        value = value.strip().removeprefix("https://github.com/").strip("/")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", value):
            raise GitHubError("اكتب المستودع بصيغة owner/repository.")
        return value

    async def get(self, client, url, **kwargs):
        try:
            response = await client.get(url, **kwargs)
        except httpx.HTTPError:
            raise GitHubError("تعذر الاتصال بـ GitHub.") from None
        if response.status_code == 404:
            raise GitHubError("المستودع غير موجود أو غير عام.")
        if response.status_code == 403:
            raise GitHubError("تجاوزت حد طلبات GitHub؛ أضف GITHUB_TOKEN.")
        if response.is_error:
            raise GitHubError(f"خطأ GitHub HTTP {response.status_code}.")
        return response

    async def search_repositories(self, query):
        params = {"q": f"{query} in:name,description,readme", "sort": "stars",
                  "order": "desc", "per_page": 8}
        async with httpx.AsyncClient(timeout=25, headers=self.headers) as client:
            return (await self.get(client, f"{API}/search/repositories", params=params)).json().get("items", [])

    async def inspect_repository(self, full_name):
        full_name = self.repo_name(full_name)
        async with httpx.AsyncClient(timeout=30, headers=self.headers, follow_redirects=True) as client:
            repo = (await self.get(client, f"{API}/repos/{full_name}")).json()
            languages = (await self.get(client, f"{API}/repos/{full_name}/languages")).json()
            tree = (await self.get(client, f"{API}/repos/{full_name}/git/trees/{repo['default_branch']}",
                                   params={"recursive": "1"})).json()
            paths = [item["path"] for item in tree.get("tree", []) if item.get("type") == "blob"]
            readme_response = await client.get(
                f"{API}/repos/{full_name}/readme",
                headers={**self.headers, "Accept": "application/vnd.github.raw"},
            )
            readme = readme_response.text[:4000] if readme_response.status_code == 200 else "غير متوفر"
        lang = ", ".join(f"{key}: {value} bytes" for key, value in
                         sorted(languages.items(), key=lambda item: -item[1])) or "غير محددة"
        return (f"المستودع: {repo['full_name']}\nالوصف: {repo.get('description') or 'بدون وصف'}\n"
                f"اللغة: {repo.get('language') or 'غير محددة'}\nاللغات: {lang}\n"
                f"النجوم: {repo.get('stargazers_count', 0)}\nآخر تحديث: {repo.get('updated_at')}\n"
                f"الرابط: {repo.get('html_url')}\n\nالملفات:\n" + "\n".join(paths[:100]) +
                ("\n[شجرة الملفات مختصرة من GitHub]" if tree.get("truncated") else "") +
                f"\n\nREADME:\n{readme}")
