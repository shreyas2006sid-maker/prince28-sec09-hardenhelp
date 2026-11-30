import asyncio

from sqlalchemy import func, select

from hardenhelp.config import get_settings
from hardenhelp.db.models import Chunk, Document, Page
from hardenhelp.db.session import make_engine, make_sessionmaker


async def run():
    engine = make_engine(get_settings())
    try:
        async with make_sessionmaker(engine)() as session:
            checks = [
                ("all documents", select(func.count()).select_from(Document)),
                (
                    "eligible documents",
                    select(func.count()).select_from(Document).where(Document.doc_type != "record"),
                ),
                ("pages", select(func.count()).select_from(Page)),
                (
                    "structure chunks",
                    select(func.count()).select_from(Chunk).where(Chunk.strategy == "structure"),
                ),
                (
                    "fixed chunks",
                    select(func.count()).select_from(Chunk).where(Chunk.strategy == "fixed"),
                ),
            ]
            for label, stmt in checks:
                print(f"{label}: {await session.scalar(stmt)}")
    finally:
        await engine.dispose()


asyncio.run(run())
