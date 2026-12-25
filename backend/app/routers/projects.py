"""
Projects, Tasks & Schedule Router (Phase 2 Part 2.3 + Phase 5 Part 1)
====================================================================

Tenant-isolated REST API under PostgreSQL RLS (`organization_id` scoped):
- GET /api/v1/projects (filter by status, search q; includes open_task_count, upcoming_schedule_count)
- POST /api/v1/projects (manual project creation)
- GET /api/v1/projects/{project_id} (detail with tasks, schedule_items, source_links)
- GET /api/v1/tasks (filter by project_id, status, due_from, due_to)
- PATCH /api/v1/tasks/{task_id} (manual status update)
- GET /api/v1/schedule-items (filter by project_id, from_date, to_date)
"""

from datetime import datetime
from typing import Any, Dict, Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field

from app.auth import get_current_user
from app.database import get_db_connection

router = APIRouter(prefix="/api/v1", tags=["Projects, Tasks & Schedule"])


class ProjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)


class TaskStatusUpdateRequest(BaseModel):
    status: Literal["todo", "in_progress", "done", "blocked"]


@router.post("/projects", status_code=status.HTTP_201_CREATED)
def create_project(
    payload: ProjectCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Manually create a tenant-scoped project (creation_source='manual')."""
    org_id = str(current_user["organization_id"])
    user_id = str(current_user["id"])

    conn = get_db_connection(org_id=org_id)
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """
            INSERT INTO projects (
                organization_id, name, description, status, created_by, creation_source
            )
            VALUES (%s, %s, %s, 'active', %s, 'manual')
            RETURNING id, organization_id, name, description, status, created_by,
                      creation_source, created_at, updated_at
            """,
            (org_id, payload.name.strip(), payload.description, user_id),
        )
        row = cur.fetchone()
        conn.commit()
        return {
            "id": str(row["id"]),
            "organization_id": str(row["organization_id"]),
            "name": row["name"],
            "description": row["description"],
            "status": row["status"],
            "created_by": str(row["created_by"]) if row["created_by"] else None,
            "creation_source": row["creation_source"],
            "open_task_count": 0,
            "upcoming_schedule_count": 0,
            "created_at": row["created_at"].isoformat(),
            "updated_at": row["updated_at"].isoformat(),
        }
    finally:
        conn.close()


@router.get("/projects")
def list_projects(
    status_filter: Optional[Literal["active", "archived"]] = Query(default=None, alias="status"),
    q: Optional[str] = Query(default=None, max_length=200),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """List projects for the caller's organization with optional status & search filters."""
    org_id = str(current_user["organization_id"])
    conn = get_db_connection(org_id=org_id)
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        clauses = ["p.organization_id = %s"]
        params: list = [org_id]
        if status_filter:
            clauses.append("p.status = %s")
            params.append(status_filter)
        if q and q.strip():
            clauses.append("(p.name ILIKE %s OR COALESCE(p.description, '') ILIKE %s)")
            like_q = f"%{q.strip()}%"
            params.extend([like_q, like_q])

        where_sql = " AND ".join(clauses)
        cur.execute(
            f"""
            SELECT p.id, p.organization_id, p.name, p.description, p.status, p.created_by,
                   p.creation_source, p.created_at, p.updated_at,
                   COUNT(DISTINCT t.id) FILTER (WHERE t.status <> 'done') AS open_task_count,
                   COUNT(DISTINCT s.id) FILTER (WHERE s.scheduled_for >= now()) AS upcoming_schedule_count
              FROM projects p
              LEFT JOIN tasks t ON t.project_id = p.id AND t.organization_id = p.organization_id
              LEFT JOIN schedule_items s ON s.project_id = p.id AND s.organization_id = p.organization_id
             WHERE {where_sql}
             GROUP BY p.id
             ORDER BY p.created_at DESC
            """,
            tuple(params),
        )
        rows = cur.fetchall()
        return {
            "projects": [
                {
                    "id": str(r["id"]),
                    "name": r["name"],
                    "description": r["description"],
                    "status": r["status"],
                    "creation_source": r["creation_source"],
                    "open_task_count": int(r["open_task_count"] or 0),
                    "upcoming_schedule_count": int(r["upcoming_schedule_count"] or 0),
                    "created_at": r["created_at"].isoformat(),
                }
                for r in rows
            ]
        }
    finally:
        conn.close()


@router.get("/projects/{project_id}")
def get_project(
    project_id: UUID,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Fetch a single project with its tasks, schedule_items, and source_links."""
    org_id = str(current_user["organization_id"])
    conn = get_db_connection(org_id=org_id)
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """
            SELECT id, organization_id, name, description, status, created_by,
                   creation_source, created_at, updated_at
              FROM projects
             WHERE id = %s AND organization_id = %s
            """,
            (str(project_id), org_id),
        )
        proj = cur.fetchone()
        if not proj:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

        cur.execute(
            """
            SELECT id, title, description, status, due_date, source_type, source_reference, created_at
              FROM tasks
             WHERE project_id = %s AND organization_id = %s
             ORDER BY created_at ASC
            """,
            (str(project_id), org_id),
        )
        tasks = [
            {
                "id": str(t["id"]),
                "title": t["title"],
                "description": t["description"],
                "status": t["status"],
                "due_date": t["due_date"].isoformat() if t["due_date"] else None,
                "source_type": t["source_type"],
                "source_reference": t["source_reference"],
                "created_at": t["created_at"].isoformat(),
            }
            for t in cur.fetchall()
        ]

        cur.execute(
            """
            SELECT id, task_id, title, scheduled_for, duration_minutes
              FROM schedule_items
             WHERE project_id = %s AND organization_id = %s
             ORDER BY scheduled_for ASC
            """,
            (str(project_id), org_id),
        )
        schedule_items = [
            {
                "id": str(s["id"]),
                "task_id": str(s["task_id"]) if s["task_id"] else None,
                "title": s["title"],
                "scheduled_for": s["scheduled_for"].isoformat(),
                "duration_minutes": s["duration_minutes"],
            }
            for s in cur.fetchall()
        ]

        cur.execute(
            """
            SELECT id, source_type, source_reference, mapped_at, mapping_confidence
              FROM project_source_links
             WHERE project_id = %s AND organization_id = %s
             ORDER BY mapped_at DESC
            """,
            (str(project_id), org_id),
        )
        source_links = [
            {
                "id": str(l["id"]),
                "source_type": l["source_type"],
                "source_reference": l["source_reference"],
                "mapped_at": l["mapped_at"].isoformat(),
                "mapping_confidence": float(l["mapping_confidence"]) if l["mapping_confidence"] is not None else None,
            }
            for l in cur.fetchall()
        ]

        return {
            "id": str(proj["id"]),
            "name": proj["name"],
            "description": proj["description"],
            "status": proj["status"],
            "creation_source": proj["creation_source"],
            "created_at": proj["created_at"].isoformat(),
            "tasks": tasks,
            "schedule_items": schedule_items,
            "source_links": source_links,
        }
    finally:
        conn.close()


@router.get("/tasks")
def list_tasks(
    project_id: Optional[UUID] = Query(default=None),
    status_filter: Optional[Literal["todo", "in_progress", "done", "blocked"]] = Query(default=None, alias="status"),
    due_from: Optional[datetime] = Query(default=None),
    due_to: Optional[datetime] = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """List/filter tasks for the caller's organization."""
    org_id = str(current_user["organization_id"])
    conn = get_db_connection(org_id=org_id)
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        clauses = ["organization_id = %s"]
        params: list = [org_id]
        if project_id:
            clauses.append("project_id = %s")
            params.append(str(project_id))
        if status_filter:
            clauses.append("status = %s")
            params.append(status_filter)
        if due_from:
            clauses.append("due_date >= %s")
            params.append(due_from)
        if due_to:
            clauses.append("due_date <= %s")
            params.append(due_to)

        cur.execute(
            f"""
            SELECT id, project_id, title, description, status, due_date, source_type, source_reference, created_at
              FROM tasks
             WHERE {' AND '.join(clauses)}
             ORDER BY created_at DESC
            """,
            tuple(params),
        )
        return {
            "tasks": [
                {
                    "id": str(r["id"]),
                    "project_id": str(r["project_id"]),
                    "title": r["title"],
                    "description": r["description"],
                    "status": r["status"],
                    "due_date": r["due_date"].isoformat() if r["due_date"] else None,
                    "source_type": r["source_type"],
                    "source_reference": r["source_reference"],
                    "created_at": r["created_at"].isoformat(),
                }
                for r in cur.fetchall()
            ]
        }
    finally:
        conn.close()


@router.patch("/tasks/{task_id}")
def update_task_status(
    task_id: UUID,
    payload: TaskStatusUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Manually update a task's status within the caller's organization."""
    org_id = str(current_user["organization_id"])
    conn = get_db_connection(org_id=org_id)
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(
            """
            UPDATE tasks
               SET status = %s, updated_at = now()
             WHERE id = %s AND organization_id = %s
            RETURNING id, project_id, title, status, updated_at
            """,
            (payload.status, str(task_id), org_id),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
        conn.commit()
        return {
            "id": str(row["id"]),
            "project_id": str(row["project_id"]),
            "title": row["title"],
            "status": row["status"],
            "updated_at": row["updated_at"].isoformat(),
        }
    finally:
        conn.close()


@router.get("/schedule-items")
def list_schedule_items(
    project_id: Optional[UUID] = Query(default=None),
    from_date: Optional[datetime] = Query(default=None),
    to_date: Optional[datetime] = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """List/filter schedule items for the caller's organization."""
    org_id = str(current_user["organization_id"])
    conn = get_db_connection(org_id=org_id)
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        clauses = ["organization_id = %s"]
        params: list = [org_id]
        if project_id:
            clauses.append("project_id = %s")
            params.append(str(project_id))
        if from_date:
            clauses.append("scheduled_for >= %s")
            params.append(from_date)
        if to_date:
            clauses.append("scheduled_for <= %s")
            params.append(to_date)

        cur.execute(
            f"""
            SELECT id, project_id, task_id, title, scheduled_for, duration_minutes
              FROM schedule_items
             WHERE {' AND '.join(clauses)}
             ORDER BY scheduled_for ASC
            """,
            tuple(params),
        )
        return {
            "schedule_items": [
                {
                    "id": str(r["id"]),
                    "project_id": str(r["project_id"]),
                    "task_id": str(r["task_id"]) if r["task_id"] else None,
                    "title": r["title"],
                    "scheduled_for": r["scheduled_for"].isoformat(),
                    "duration_minutes": r["duration_minutes"],
                }
                for r in cur.fetchall()
            ]
        }
    finally:
        conn.close()
