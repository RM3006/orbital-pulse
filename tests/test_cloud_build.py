from __future__ import annotations

from launch_atlas.storage.snapshots import _code_revision

from scripts.cloud_build_worker import ROOT, build_id_from_operation, source_files


def test_image_inputs_cover_the_code_hash_and_nothing_private() -> None:
    names = {path.relative_to(ROOT).as_posix() for path in source_files()}

    assert {
        "Dockerfile.worker",
        "models/profiles.yml.example",
        "models/dbt_project.yml",
        "models/marts/docs.md",
        "pipelines/launch_atlas/cloud_pipeline.py",
    } <= names
    # Every file in the snapshot code hash must reach the image, or the hashes would differ.
    assert (
        len([n for n in names if n != "Dockerfile.worker" and not n.endswith(".example")])
        == _code_revision(ROOT)["source_file_count"]
    )
    assert all(
        name in {"Dockerfile.worker", "pyproject.toml", "uv.lock"}
        or name.startswith(("pipelines/launch_atlas/", "models/"))
        for name in names
    )
    assert not any(
        part in name for name in names for part in (".env", ".tfvars", "tfstate", "credential")
    )


def test_cloud_build_operation_exposes_build_id_in_metadata() -> None:
    assert (
        build_id_from_operation(
            {"metadata": {"build": {"id": "regional-build-id", "status": "QUEUED"}}}
        )
        == "regional-build-id"
    )


def test_cloud_build_operation_falls_back_to_response_resource_name() -> None:
    assert (
        build_id_from_operation(
            {"response": {"name": "projects/project/locations/europe-west1/builds/build-id"}}
        )
        == "build-id"
    )


def test_cloud_build_operation_without_build_id_is_not_guessed() -> None:
    assert build_id_from_operation({"name": "operations/build/project/op-id"}) is None
