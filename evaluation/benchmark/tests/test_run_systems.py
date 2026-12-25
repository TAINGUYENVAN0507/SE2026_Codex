import json

import pytest
import run_systems as rs


def test_a_restarted_run_skips_the_clips_already_done(tmp_path):
    out = tmp_path / "r1.jsonl"
    out.write_text(json.dumps({"id": "a", "text": "x"}) + "\n", encoding="utf-8")
    assert rs.pending([{"id": "a"}, {"id": "b"}], out) == [{"id": "b"}]


def test_a_line_cut_by_a_crash_is_dropped_and_run_again(tmp_path):
    out = tmp_path / "r1.jsonl"
    out.write_text(json.dumps({"id": "a", "text": "x"}) + '\n{"id": "b", "te', encoding="utf-8")
    assert rs.pending([{"id": "a"}, {"id": "b"}], out) == [{"id": "b"}]
    assert out.read_text(encoding="utf-8") == json.dumps({"id": "a", "text": "x"}) + "\n"


def test_systems_file_is_complete():
    systems = rs.load_systems()
    assert {"before", "after"} <= set(systems)
    for spec in systems.values():
        assert spec["engine"] in rs.ENGINES
        assert spec["device"] in ("cuda", "cpu")
        for key in ("name", "params", "licence", "open_licence", "word_timestamps", "source_url"):
            assert key in spec, f"{spec['id']} thiếu {key}"
        # Model ngoài sản phẩm phải ghim đúng phiên bản đã đo.
        assert spec["engine"] == "product" or len(spec["revision"]) == 40


def test_jobs_cover_every_system_on_every_suite():
    systems = {
        "before": {"id": "before", "repeats": 3},
        "x": {"id": "x", "repeats": 1},
    }
    jobs = rs.jobs(systems, ["fleurs", "ggroup"], ["before", "x"])
    assert jobs == [
        ("before", "fleurs", 1),
        ("before", "fleurs", 2),
        ("before", "fleurs", 3),
        ("before", "ggroup", 1),
        ("x", "fleurs", 1),
        ("x", "ggroup", 1),
    ]


def test_long_suite_only_runs_systems_with_word_timestamps():
    systems = {
        "q": {"id": "q", "repeats": 1, "word_timestamps": False},
        "w": {"id": "w", "repeats": 1, "word_timestamps": True},
    }
    assert rs.jobs(systems, ["long"], ["q", "w"]) == [("w", "long", 1)]


def test_private_suites_are_written_to_the_ignored_folder():
    assert rs.run_file("vimd", "before", 1).is_relative_to(rs.PRIVATE_RUNS)
    assert rs.run_file("ggroup", "before", 1).is_relative_to(rs.PRIVATE_RUNS)
    assert rs.run_file("long", "before", 1).is_relative_to(rs.PRIVATE_RUNS)
    assert not rs.run_file("fleurs", "before", 1).is_relative_to(rs.PRIVATE_RUNS)


def test_unknown_system_is_rejected():
    with pytest.raises(SystemExit):
        rs.main(["quality", "--systems", "khong-co", "--suites", "fleurs"])


def test_language_tag_is_removed_from_the_transcript():
    assert rs.transcript_only("language Vietnamese<asr_text>Xin chào.") == "Xin chào."
    assert rs.transcript_only(" Xin chào. ") == "Xin chào."


def test_wav_bytes_can_be_read_back():
    import io
    import wave

    with wave.open(io.BytesIO(rs._wav_bytes(b"\x01\x00" * 160, 16000))) as w:
        assert (w.getframerate(), w.getnframes(), w.getnchannels()) == (16000, 160, 1)


def test_the_nvidia_card_is_chosen_over_the_integrated_one():
    listing = (
        "Available devices:\n"
        "  Vulkan0: Intel(R) UHD Graphics (CML GT2) (11834 MiB, 7337 MiB free)\n"
        "  Vulkan1: NVIDIA GeForce GTX 1650 Ti (4342 MiB, 2684 MiB free)\n"
    )
    assert rs.nvidia_device(listing) == "Vulkan1"


def test_the_cuda_build_does_not_print_the_card_maker():
    listing = "Available devices:\n  CUDA0: Tesla T4 (15095 MiB, 14993 MiB free)\n"
    assert rs.nvidia_device(listing) == "CUDA0"


def test_llama_keeps_the_library_path_of_the_machine(monkeypatch):
    """Kaggle để libcuda.so.1 trong LD_LIBRARY_PATH; ghi đè thì llama.cpp không thấy card."""
    monkeypatch.setenv("LD_LIBRARY_PATH", "/usr/local/nvidia/lib64")
    assert rs.llama_env()["LD_LIBRARY_PATH"] == f"{rs.LLAMA}:/usr/local/nvidia/lib64"
    monkeypatch.delenv("LD_LIBRARY_PATH")
    assert rs.llama_env()["LD_LIBRARY_PATH"] == str(rs.LLAMA)


def test_memory_in_a_container_is_the_growth_of_the_whole_card():
    """Trong container, nvidia-smi không liệt kê process nên phải lấy cả card trừ mức ban đầu."""
    assert rs.vram_in_use({}, [7], whole_card=2600.0) == 2600.0
    assert rs.vram_in_use({99: 500.0}, [7], whole_card=2600.0) == 2600.0
    # Máy có desktop: chỉ tính process của mình, không tính trình duyệt đang mở.
    assert rs.vram_in_use({7: 900.0, 99: 500.0}, [7, 8], whole_card=None) == 900.0
    assert rs.vram_in_use({99: 500.0}, [7], whole_card=None) == 0.0


def test_no_nvidia_card_is_an_error_instead_of_a_slow_run():
    with pytest.raises(RuntimeError, match="NVIDIA"):
        rs.nvidia_device("Available devices:\n  Vulkan0: Intel(R) UHD Graphics\n")


@pytest.fixture
def one_clip_suite(tmp_path, monkeypatch):
    """Benchmark một clip, một hệ thống; nạp model là lỗi."""
    monkeypatch.setattr(rs, "RUNS", tmp_path)
    monkeypatch.setattr(rs.cm, "read_manifest", lambda _path: ([], [{"id": "a"}]))

    def load(_spec):
        raise AssertionError("đã nạp model")

    monkeypatch.setitem(rs.ENGINES, "fake", load)
    return {"id": "x", "engine": "fake"}


def _finish(system, suite):
    out = rs.run_file(suite, system, 1)
    out.parent.mkdir(parents=True)
    out.write_text(json.dumps({"id": "a", "text": "x"}) + "\n", encoding="utf-8")
    meta = rs.meta_file(system, suite, 1)
    meta.parent.mkdir(parents=True, exist_ok=True)
    meta.write_text("môi trường của lượt đã chạy", encoding="utf-8")
    return meta


def test_a_finished_run_is_not_loaded_again_and_keeps_its_environment(one_clip_suite):
    meta = _finish("x", "fleurs")
    rs.quality(one_clip_suite, [("x", "fleurs", 1)])
    assert meta.read_text(encoding="utf-8") == "môi trường của lượt đã chạy"


def test_only_runs_with_clips_left_are_unfinished(one_clip_suite):
    _finish("x", "fleurs")
    planned = [("x", "fleurs", 1), ("x", "noisy", 1)]
    assert rs.unfinished(planned) == [("x", "noisy", 1)]


def test_a_measured_speed_is_kept(one_clip_suite, tmp_path):
    done = tmp_path / "speed" / "x.json"
    done.parent.mkdir()
    done.write_text("đã đo", encoding="utf-8")
    rs.speed(one_clip_suite)
    assert done.read_text(encoding="utf-8") == "đã đo"
