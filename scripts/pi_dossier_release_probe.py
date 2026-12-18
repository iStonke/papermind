"""Transactional dossier smoke test used only by the pinned Pi release."""
import asyncio
import json
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI
from sqlalchemy import text

from app.core.auth import create_access_token
from app.core.config import get_settings
from app.core.deps import authenticate_request, token_secret
from app.core.errors import install_exception_handlers
from app.core.production import validate_production_security
from app.db.session import AppSessionLocal, SessionLocal, app_engine, engine, get_db
from app.models.correspondent import Correspondent
from app.models.document import Document
from app.models.user import User
from app.routers.case_files import router

EXPECTED_SCHEMA = "128_case_file_summaries"


def add_document(db, owner, correspondent, kind="Rechnung", deleted=False):
    db.add(Document(owner_id=owner, correspondent_id=correspondent,
                    document_type=kind, original_filename="Synthetischer Prüfbeleg.pdf",
                    is_deleted=deleted))


async def check_routes(connection, owner, other_owner, correspondent):
    app = FastAPI(dependencies=[Depends(authenticate_request)])
    install_exception_handlers(app)
    app.include_router(router)

    def private_session():
        with AppSessionLocal(bind=connection, join_transaction_mode="create_savepoint") as db:
            yield db

    app.dependency_overrides[get_db] = private_session
    headers = {"Authorization": "Bearer " + create_access_token(owner, token_secret(), 120)}
    foreign = {"Authorization": "Bearer " + create_access_token(other_owner, token_secret(), 120)}
    base = "/api/case-files"
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                                 base_url="http://dossier-release.test") as client:
        assert (await client.get(base + "/suggestions")).status_code == 401, "anonymous access"
        response = await client.get(base + "/suggestions", headers=headers)
        assert response.status_code == 200, "suggestions GET"
        suggestions = response.json()["items"]
        proposal = next(item for item in suggestions if item["title"] == "Unterlagen zu Prüfstadtwerke")
        assert proposal["document_count"] == 6 and len(proposal["examples"]) == 3, "suggestion membership"
        response = await client.get(base + "/suggestions", headers=foreign)
        assert response.status_code == 200 and response.json()["items"] == [], "owner isolation"
        response = await client.get(base, headers=headers)
        assert response.status_code == 200 and response.json()["items"] == [], "unconfirmed suggestion wrote data"

        rules = proposal["rules_json"]
        rules["group"]["rules"].append(dict(field="document_type", op="equals", value="Rechnung"))
        response = await client.post(base + "/rules/preview", headers=headers, json={"rules_json": rules})
        assert response.status_code == 200 and response.json()["total"] == 5, "edited draft preview"
        response = await client.post(base, headers=headers, json={
            "title": "Synthetisches Prüfdossier", "rules_enabled": True, "rules_json": rules,
        })
        assert response.status_code == 201 and response.json()["document_count"] == 5, "dossier creation"
        file_id = response.json()["id"]

        with AppSessionLocal(bind=connection, join_transaction_mode="create_savepoint") as db:
            db.info["owner_id"] = str(owner)
            add_document(db, owner, correspondent)
            db.commit()

        response = await client.get(base + "/" + file_id, headers=headers)
        assert response.status_code == 200 and response.json()["document_count"] == 6, "automatic assignment"
        assert all(link["origin"] == "rule" for link in response.json()["links"]), "rule provenance"


def main():
    validate_production_security(get_settings(), AppSessionLocal)
    with app_engine.connect() as app_connection:
        role = app_connection.scalar(text("SELECT current_user"))
    ids = [uuid4() for _ in range(3)]
    owner, other_owner, correspondent = ids
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            connection.exec_driver_sql("SET LOCAL statement_timeout = '15s'")
            connection.exec_driver_sql("SET LOCAL lock_timeout = '3s'")
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == EXPECTED_SCHEMA
            with SessionLocal(bind=connection, join_transaction_mode="create_savepoint") as db:
                db.add_all(User(id=user, username=f"dossier-release-{user.hex}", password_hash="disabled")
                           for user in (owner, other_owner))
                db.flush()
                db.add(Correspondent(id=correspondent, owner_id=owner, name="Prüfstadtwerke"))
                db.flush()
                for kind in ["Rechnung"] * 5 + ["Vertrag"]:
                    add_document(db, owner, correspondent, kind)
                add_document(db, owner, correspondent, deleted=True)
                db.commit()

            quoted_role = connection.dialect.identifier_preparer.quote(role)
            connection.exec_driver_sql("SET LOCAL ROLE " + quoted_role)
            asyncio.run(check_routes(connection, owner, other_owner, correspondent))
        finally:
            transaction.rollback()

    with SessionLocal() as db:
        assert not any(db.get(User, user) for user in (owner, other_owner)), "synthetic rows persisted"
    print(json.dumps({"suggestions": True, "owner_isolation": True, "edited_preview": True,
                      "confirmed_creation": True, "automatic_membership": True, "test_data_rolled_back": True}))


if __name__ == "__main__":
    main()
