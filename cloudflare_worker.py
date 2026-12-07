from workers import WorkerEntrypoint, asgi
from app.main import app
from crawler import crawl_batch

class Default(WorkerEntrypoint):
    async def fetch(self, request):
        return await asgi.fetch(app, request, self.env)

    async def scheduled(self, controller, env, ctx):
        seeds = [x.strip() for x in str(getattr(self.env,"SEED_URLS","https://www.iana.org")).split(",") if x.strip()]
        maximum = int(getattr(self.env,"MAX_PAGES","20"))
        result = await crawl_batch(self.env.DB,seeds,maximum)
        print({"event":"amazing_crawl","cron":controller.cron,**result})
