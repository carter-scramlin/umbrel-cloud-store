"""Run in the Compose server against a disposable, unpaired instance."""
import os
import struct
import time
from pathlib import Path

from app.models import User
from app.slicing.views import agent
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

client = Client(HTTP_HOST="127.0.0.1:3334")
user = User.objects.get(email="root@example.com")
assert user.check_password(os.environ["OBICO_INITIAL_PASSWORD"])
client.force_login(user, backend="app.accounts.SyndicateSpecificBackend")
base = "/api/v1/slicing/"
assert client.get("/slicing/").status_code == 200
assert client.get(base + "profiles/").json()["healthy"]
try:
    agent("ifs")
except ValueError as exc:
    assert "Connect an AD5X" in str(exc), exc
else:
    raise AssertionError("Expected unpaired agent")

if os.getenv("CHECK_RESTART"):
    job = client.get(base + "jobs/").json()["items"][0]
    assert job["state"] == "done"
    assert job["sha256"] == Path("/data/test.sha").read_text()
    assert client.get(base + "jobs/" + job["id"] + "/project/").status_code == 200
else:
    # A closed tetrahedron, millimetres.
    vertices = [(0, 0, 0), (10, 0, 0), (0, 10, 0), (0, 0, 10)]
    faces = [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)]
    stl = struct.pack("<80sI", b"solid test", len(faces))
    for a, b, c in faces:
        stl += struct.pack("<12fH", 0, 0, 0, *vertices[a], *vertices[b], *vertices[c], 0)
    src = SimpleUploadedFile("test.stl", stl)
    project = client.post(base + "projects/", {"file": src}).json()["id"]

    def wait_for(kind):
        for _ in range(100):
            row = client.get(base + kind + "/").json()["items"][0]
            if row["state"] not in ("queued", "running"):
                assert row["state"] == "done", row
                return row
            time.sleep(1)
        raise TimeoutError(kind)

    wait_for("projects")
    spec = dict(
        quality="0.20",
        objects=[dict(project=project, x=90, y=90, rotation=[0, 0, 0], scale=1, tool=0)],
        tools=[dict(material="PLA", color="#0088CC")],
    )
    job_id = client.post(base + "jobs/", spec, content_type="application/json").json()["id"]
    job = wait_for("jobs")
    assert job_id == job["id"]
    assert job["summary"]["weight"] > 0
    Path("/data/test.sha").write_text(job["sha256"])
print("Verified private agent socket and persisted slice")
