"""Run rendering and measurement jobs across workers."""

import multiprocessing as mp
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import pairwise

# Several contiguous ranges per worker balance uneven design costs and keep Arrow reads local.
SHARDS_PER_WORKER = 8


def _run(process, renderer, collect, record, indices):
    results, failures = [], {}
    for index in indices:
        try:
            result = process(renderer, index)
        except Exception as exc:
            if not record or isinstance(exc, MemoryError):
                exc.add_note(f"Dataset index {index}")
                raise
            failures[index] = f"{type(exc).__name__}: {exc}"
        else:
            if collect:
                results.append(result)
    return tuple(results), failures


def _init_worker(job):
    global _job
    if isinstance(job, bytes):
        import pickle

        job = pickle.loads(job)
    _job = job


def _worker(shard):
    process, renderer, collect, record = _job
    return _run(process, renderer, collect, record, shard), (
        renderer.unresolved_fonts,
        renderer.unresolved_glyphs,
    )


def _validate_workers(workers: int) -> None:
    if type(workers) is not int or workers < 1:
        raise ValueError("workers must be positive")


def _execute(
    process, workers, total, renderer, *, collect=False, on_error="raise", start_method=None
):
    """Run in index order within each shard. Only measurement retains per-item results."""
    _validate_workers(workers)
    if on_error not in ("raise", "record"):
        raise ValueError("on_error must be 'raise' or 'record'")
    if start_method not in (None, "spawn", "fork") or (
        start_method == "fork" and sys.platform != "linux"
    ):
        raise ValueError("start_method must be 'spawn' or, on Linux, 'fork'")
    record = on_error == "record"
    if not total:
        return (), {}

    if workers == 1:
        return _run(process, renderer, collect, record, range(total))
    method = start_method or ("spawn" if sys.platform == "darwin" else "fork")
    if method not in mp.get_all_start_methods():
        raise RuntimeError("Multiple workers unavailable. Use workers=1 on this platform.")

    renderer._sync_registry()
    job = (process, renderer, collect, record)
    if method == "spawn":
        from .spawn import pack

        job = pack(job)

    workers = min(workers, total)
    count = min(total, workers * SHARDS_PER_WORKER)
    bounds = [i * total // count for i in range(count + 1)]
    parts = [range(start, stop) for start, stop in pairwise(bounds)]
    with ProcessPoolExecutor(
        workers, mp_context=mp.get_context(method), initializer=_init_worker, initargs=(job,)
    ) as pool:
        chunks = list(pool.map(_worker, parts))
    for _, (missing, glyphs) in chunks:
        renderer._unresolved_glyphs.update(glyphs)
        renderer._unresolved_fonts.update(missing)
    return (
        tuple(item for (results, _), _ in chunks for item in results),
        {i: error for (_, failures), _ in chunks for i, error in failures.items()},
    )
