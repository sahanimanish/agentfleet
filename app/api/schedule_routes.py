"""Scheduled prompt CRUD, enable/disable, and run-now endpoints."""

from __future__ import annotations

import threading

from flask import Flask, jsonify, request

from app.jobs.scheduler import TaskScheduler


def register_schedule_routes(app: Flask, scheduler: TaskScheduler) -> None:
    """Register /api/schedules* endpoints."""

    @app.get("/api/schedules")
    def list_schedules():
        return jsonify({"schedules": scheduler.list_schedules()})

    @app.post("/api/schedules")
    def create_schedule():
        data = request.get_json(silent=True) or {}
        try:
            item = scheduler.create_schedule(data)
            return jsonify({"schedule": item}), 201
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400

    @app.get("/api/schedules/<schedule_id>")
    def get_schedule(schedule_id: str):
        item = scheduler.get_schedule(schedule_id)
        if item is None:
            return jsonify({"error": "Schedule not found"}), 404
        return jsonify({"schedule": item})

    @app.put("/api/schedules/<schedule_id>")
    def update_schedule(schedule_id: str):
        data = request.get_json(silent=True) or {}
        item = scheduler.update_schedule(schedule_id, data)
        if item is None:
            return jsonify({"error": "Schedule not found"}), 404
        return jsonify({"schedule": item})

    @app.post("/api/schedules/<schedule_id>/enabled")
    def toggle_schedule_enabled(schedule_id: str):
        data = request.get_json(silent=True) or {}
        current = scheduler.get_schedule(schedule_id)
        if current is None:
            return jsonify({"error": "Schedule not found"}), 404
        enabled = (
            (not current["enabled"])
            if "enabled" not in data
            else bool(data["enabled"])
        )
        updated = scheduler.set_enabled(schedule_id, enabled)
        return jsonify({"schedule": updated})

    @app.delete("/api/schedules/<schedule_id>")
    def delete_schedule(schedule_id: str):
        ok = scheduler.delete_schedule(schedule_id)
        if not ok:
            return jsonify({"error": "Schedule not found"}), 404
        return jsonify({"deleted": True, "id": schedule_id})

    @app.post("/api/schedules/<schedule_id>/run")
    def run_schedule_now(schedule_id: str):
        if scheduler.get_schedule(schedule_id) is None:
            return jsonify({"error": "Schedule not found"}), 404
        threading.Thread(
            target=scheduler.run_now,
            args=(schedule_id,),
            name=f"sched-run-{schedule_id}",
            daemon=True,
        ).start()
        return jsonify({"triggered": True, "id": schedule_id}), 202
