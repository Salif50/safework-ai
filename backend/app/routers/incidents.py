"""Incident lifecycle, analytics aggregations, and PDF/CSV/JSON report routes."""

from __future__ import annotations

import csv
import io
from typing import Annotated, Literal
from uuid import UUID
from xml.sax.saxutils import escape

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select

from backend.app.config import db_transaction, storage_dir
from backend.app.database import Analysis, Incident, now
from backend.app.routers.analysis import session_details
from backend.app.schemas import IncidentUpdate

router = APIRouter(tags=["incidents-analytics"])


@router.get("/incidents")
def incidents(
    response: Response,
    offset: int = 0,
    limit: int = 50,
    status: str | None = None,
    equipment: str | None = None,
    session_id: UUID | None = None,
    query: Annotated[str | None, Query(max_length=80)] = None,
    order: Literal["newest", "oldest"] = "newest",
):
    direction = (
        Incident.created_at.desc() if order == "newest" else Incident.created_at.asc()
    )
    with db_transaction() as db:
        statement = select(Incident)
        count_stmt = select(func.count()).select_from(Incident)
        filters = []
        if status:
            filters.append(Incident.status == status)
        else:
            filters.append(Incident.status != "ARCHIVED")
        if equipment:
            filters.append(Incident.equipment == equipment)
        if session_id:
            filters.append(Incident.analysis_id == session_id)
        if query:
            filters.append(
                or_(
                    Incident.equipment.icontains(query, autoescape=True),
                    Incident.comment.icontains(query, autoescape=True),
                )
            )
        for cond in filters:
            statement = statement.where(cond)
            count_stmt = count_stmt.where(cond)
        total = db.scalar(count_stmt) or 0
        rows = db.scalars(
            statement.order_by(direction, Incident.id)
            .offset(max(0, offset))
            .limit(min(max(limit, 1), 100))
        ).all()
        response.headers["X-Total-Count"] = str(total)
        return jsonable_encoder(rows)


@router.get("/incidents/{identifier}")
def get_incident(identifier: UUID):
    with db_transaction() as db:
        record = db.get(Incident, identifier)
        if record is None:
            raise HTTPException(404, "Incident introuvable.")
        session = db.get(Analysis, record.analysis_id)
        payload = jsonable_encoder(record)
        payload["session"] = (
            {
                "id": str(session.id),
                "name": session.name,
                "source": session.source,
                "model": session.model,
            }
            if session
            else None
        )
        return payload


@router.get("/incidents/{identifier}/snapshot")
def incident_snapshot(identifier: UUID):
    with db_transaction() as db:
        record = db.get(Incident, identifier)
        if record is None:
            raise HTTPException(404, "Incident introuvable.")
        session_id = record.analysis_id
    path = storage_dir() / str(session_id) / "incidents" / f"{identifier}.jpg"
    if not path.is_file():
        raise HTTPException(404, "Capture d’incident indisponible.")
    return FileResponse(path, media_type="image/jpeg")


@router.patch("/incidents/{identifier}")
def change_incident(identifier: UUID, update_data: IncidentUpdate):
    with db_transaction() as db:
        record = db.get(Incident, identifier, with_for_update=True)
        if record is None:
            raise HTTPException(404, "Incident introuvable.")
        record.status, record.comment = update_data.status, update_data.comment
        record.resolved_at = now() if update_data.status == "RESOLVED" else None
        return jsonable_encoder(record)


@router.delete("/incidents/{identifier}", status_code=204)
def archive_incident(identifier: UUID):
    with db_transaction() as db:
        record = db.get(Incident, identifier, with_for_update=True)
        if record is None:
            raise HTTPException(404, "Incident introuvable.")
        if record.status not in {"RESOLVED", "FALSE_POSITIVE", "ARCHIVED"}:
            raise HTTPException(
                409, "Seuls les incidents clôturés peuvent être archivés."
            )
        record.status = "ARCHIVED"


@router.get("/analytics/incidents")
def incident_stats():
    with db_transaction() as db:
        rows = db.execute(
            select(Incident.equipment, func.count())
            .where(Incident.status != "ARCHIVED")
            .group_by(Incident.equipment)
        )
        equipment = {name: count for name, count in rows}
        by_status = dict(
            db.execute(select(Incident.status, func.count()).group_by(Incident.status))
            .all()
        )
        days = db.execute(
            select(func.date(Incident.created_at), func.count())
            .where(Incident.status != "ARCHIVED")
            .group_by(func.date(Incident.created_at))
            .order_by(func.date(Incident.created_at))
        )
        return {
            "equipment": equipment,
            "by_status": by_status,
            "daily": [{"day": str(day), "count": count} for day, count in days],
        }


@router.get("/analytics/compliance")
def compliance_stats():
    data = overview()
    return {
        "counts": data["observations"],
        "rate": data["compliance_rate"],
        "indeterminate_ratio": data["indeterminate_ratio"],
    }


@router.get("/analytics/sessions")
def session_metrics():
    with db_transaction() as db:
        rows = db.scalars(
            select(Analysis)
            .where(Analysis.status.in_(["COMPLETED", "STOPPED"]))
            .order_by(Analysis.created_at.desc())
            .limit(20)
        ).all()
    return [
        {
            "id": str(row.id),
            "name": row.name,
            "source": row.source,
            "status": row.status,
            "model": row.model,
            "created_at": row.created_at.isoformat(),
            "frames": row.result.get("frames", 0),
            "fps": row.result.get("fps"),
            "latency_ms": row.result.get("latency_ms"),
            "device": row.result.get("device"),
            "tracked_people": row.result.get("tracked_people", 0),
            "observations": row.result.get("observations", {}),
        }
        for row in rows
    ]


@router.get("/analytics/overview")
def overview():
    with db_transaction() as db:
        recent = db.scalars(
            select(Analysis).order_by(Analysis.created_at.desc()).limit(10)
        ).all()
        recent_incidents = db.scalars(
            select(Incident)
            .where(Incident.status != "ARCHIVED")
            .order_by(Incident.created_at.desc())
            .limit(8)
        ).all()
        complete = Analysis.status.in_(["COMPLETED", "STOPPED"])
        counts = dict.fromkeys(["COMPLIANT", "NON_COMPLIANT", "UNKNOWN", "PENDING"], 0)
        for res in db.scalars(select(Analysis.result).where(complete)):
            for state, count in res.get("observations", {}).items():
                if state in counts:
                    counts[state] += count
        known = counts["COMPLIANT"] + counts["NON_COMPLIANT"]
        total_obs = sum(counts.values())
        return {
            "sessions": db.scalar(
                select(func.count()).select_from(Analysis).where(complete)
            ),
            "incidents": db.scalar(
                select(func.count())
                .select_from(Incident)
                .where(Incident.status != "ARCHIVED")
            ),
            "open_incidents": db.scalar(
                select(func.count())
                .select_from(Incident)
                .where(Incident.status == "OPEN")
            ),
            "observations": counts,
            "compliance_rate": counts["COMPLIANT"] / known if known else None,
            "indeterminate_ratio": (
                (counts["UNKNOWN"] + counts["PENDING"]) / total_obs
                if total_obs
                else None
            ),
            "recent": jsonable_encoder(recent),
            "recent_incidents": jsonable_encoder(recent_incidents),
            "sources": dict(
                db.execute(
                    select(Analysis.source, func.count())
                    .where(complete)
                    .group_by(Analysis.source)
                )
                .all()
            ),
        }


def _brand_logo():
    from reportlab.graphics.shapes import Circle, Drawing, Polygon
    from reportlab.lib.colors import HexColor, white

    logo = Drawing(40, 40)
    logo.add(
        Polygon(
            [20, 38, 35, 31, 32, 12, 20, 3, 8, 12, 5, 31],
            fillColor=HexColor("#059669"),
            strokeColor=HexColor("#047857"),
        )
    )
    logo.add(Circle(20, 21, 5, fillColor=white, strokeColor=white))
    return logo


@router.get("/reports/incidents")
def export_incidents(format: Literal["csv", "pdf", "json"] = "csv"):
    with db_transaction() as db:
        entries = db.scalars(
            select(Incident)
            .where(Incident.status != "ARCHIVED")
            .order_by(Incident.created_at.desc())
        ).all()
    if format == "json":
        return jsonable_encoder(entries)
    if format == "pdf":
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

        buffer = io.BytesIO()
        styles = getSampleStyleSheet()
        content = [
            _brand_logo(),
            Paragraph("SafeWork AI — Rapport consolidé des incidents", styles["Title"]),
            Paragraph(
                escape(f"Généré le {now().strftime('%d/%m/%Y à %H:%M UTC')}"),
                styles["BodyText"],
            ),
            Paragraph(
                escape(f"Nombre total d’incidents actifs : {len(entries)}"),
                styles["BodyText"],
            ),
            Paragraph(
                "Ce document constitue une aide à la décision et ne remplace pas un contrôle réglementaire certifié.",
                styles["Italic"],
            ),
            Spacer(1, 12),
        ]
        if not entries:
            content.append(Paragraph("Aucun incident enregistré.", styles["BodyText"]))
        for entry in entries:
            ts = entry.evidence.get("timestamp")
            conf = entry.evidence.get("confidence")
            sev = entry.evidence.get("severity", "WARNING")
            ts_str = f"{ts:.2f} s" if isinstance(ts, (int, float)) else "—"
            conf_str = f"{conf:.0%}" if isinstance(conf, (int, float)) else "—"
            line = (
                f"[{entry.status}] {entry.equipment.upper()} ({sev}) · "
                f"{entry.created_at.strftime('%Y-%m-%d %H:%M UTC')} · t={ts_str} · conf={conf_str}"
            )
            if entry.comment:
                line += f" · Note : {entry.comment}"
            content.append(Paragraph(escape(line), styles["BodyText"]))
        SimpleDocTemplate(
            buffer, title="Rapport des incidents SafeWork AI", author="SafeWork AI"
        ).build(content)
        return Response(
            buffer.getvalue(),
            media_type="application/pdf",
            headers={"Content-Disposition": "attachment; filename=incidents.pdf"},
        )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "id",
            "session",
            "equipment",
            "severity",
            "status",
            "observed_at",
            "seconds",
            "confidence",
            "comment",
        ]
    )
    for entry in entries:
        writer.writerow(
            [
                entry.id,
                entry.analysis_id,
                entry.equipment,
                entry.evidence.get("severity", "WARNING"),
                entry.status,
                entry.created_at.isoformat(),
                entry.evidence.get("timestamp"),
                entry.evidence.get("confidence"),
                entry.comment,
            ]
        )
    return Response(
        buffer.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=incidents.csv"},
    )


@router.get("/reports/sessions/{identifier}")
def report(identifier: UUID, format: Literal["json", "csv", "pdf"] = "pdf"):
    details = session_details(identifier)
    if format == "json":
        return details
    if format == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        if details["source"] == "image":
            writer.writerow(
                ["person", "compliance", "equipment", "state", "confidence"]
            )
            for index, person in enumerate(details["result"].get("people", []), 1):
                for name, value in person["equipment"].items():
                    writer.writerow(
                        [
                            index,
                            person["state"],
                            name,
                            value["state"],
                            value["confidence"],
                        ]
                    )
        else:
            writer.writerow(["equipment", "severity", "status", "seconds", "confidence"])
            for item in details["incidents"]:
                writer.writerow(
                    [
                        item["equipment"],
                        item["evidence"].get("severity", "WARNING"),
                        item["status"],
                        item["evidence"].get("timestamp"),
                        item["evidence"].get("confidence"),
                    ]
                )
        return Response(buffer.getvalue(), media_type="text/csv")

    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Image as ReportImage
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    buffer = io.BytesIO()
    styles = getSampleStyleSheet()
    labels = {
        "COMPLIANT": "Conformes",
        "NON_COMPLIANT": "Non conformes",
        "UNKNOWN": "Indéterminées",
        "PENDING": "En vérification",
    }
    observations = details["result"].get("observations", {})
    settings = details["config"]
    required = ", ".join(settings.get("required", [])) or "aucun"
    observations_text = (
        ", ".join(
            f"{labels.get(key, key)} {value}" for key, value in observations.items()
        )
        or "aucune"
    )
    lines = [
        f"Rapport {identifier}",
        f"Généré le {now().strftime('%d/%m/%Y à %H:%M UTC')}",
        f"Source {details['source']} | {details['name']}",
        f"Modèle {details['model']}",
        f"Règles appliquées : {required}. Seuil {settings.get('threshold', 0.5):.0%}. Confirmation {settings.get('confirmation_seconds', 3):g} s.",
        f"Statut {details['status']}",
        f"Observations : {observations_text}.",
        "Les résultats constituent une aide à la décision et ne constituent pas une certification réglementaire. Un EPI non observé reste indéterminé.",
        *(
            (
                f"{item['equipment']} ({item['evidence'].get('severity', 'WARNING')}) | {item['status']} | "
                + (
                    f"{item['evidence']['timestamp']:.2f} s"
                    if isinstance(item["evidence"].get("timestamp"), (int, float))
                    else "observation ponctuelle"
                )
            )
            for item in details["incidents"]
        ),
    ]
    content = [_brand_logo(), Paragraph("SafeWork AI", styles["Title"])]
    content.extend(Paragraph(escape(line), styles["BodyText"]) for line in lines)
    folder = storage_dir() / str(identifier)
    still = folder / ("result.jpg" if details["source"] == "image" else "snapshot.jpg")
    if still.is_file():
        asset = ReportImage(str(still))
        scale = min(420 / asset.imageWidth, 260 / asset.imageHeight, 1)
        asset.drawWidth, asset.drawHeight = (
            asset.imageWidth * scale,
            asset.imageHeight * scale,
        )
        content.extend(
            [Spacer(1, 12), Paragraph("Capture annotée", styles["Heading3"]), asset]
        )
    SimpleDocTemplate(
        buffer, title="Rapport d’analyse SafeWork AI", author="SafeWork AI"
    ).build(content)
    return Response(buffer.getvalue(), media_type="application/pdf")
