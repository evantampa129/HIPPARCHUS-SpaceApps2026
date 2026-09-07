"""Layout and wiring of the experimental hipparchus gradio lab. All logic lives in lab_helpers.py.

Run locally (CPU only, nothing is deployed):
    cd backend && .venv/bin/python ../gradio_lab/app.py --port 7871
gradio is imported lazily, so importing this file never needs it.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab_helpers as L  # noqa: E402

JOB = "hipparchus_lab_job"   # one shared concurrency id: all tabs together run one job at a time
DETECTORS = [f"SPHEREx-D{i}" for i in range(1, 7)]


def build_app():
    try:
        import gradio as gr
    except ImportError as e:  # not installed: say so instead of a bare traceback
        raise ImportError("gradio is not installed in this environment. Install it yourself "
                          "(pip install -r gradio_lab/requirements.txt) in a separate venv.") from e

    ids = [t["id"] for t in L.presets()]

    def tab_out(r: L.TabResult, ledger):
        return r.markdown, gr.update(headers=r.headers or None, value=r.rows), r.data, L.ledger_add(ledger, r)

    def wire(btn, fn, inputs, outputs):
        # concurrency_limit=1 plus a shared id: a single job at a time across the whole app
        btn.click(fn, inputs, outputs, concurrency_limit=1, concurrency_id=JOB)

    with gr.Blocks(title="hipparchus scientific lab (experimental)") as demo:
        gr.Markdown(f"# hipparchus scientific lab\n**{L.EXPERIMENTAL_BANNER}**\n\n{L.NASA_NOTICE}")
        net = gr.Checkbox(False, label="allow bounded network queries (also needs HIPPARCHUS_LAB_ALLOW_NETWORK=1 on the host); "
                                       "default off: cached files only")
        ledger = gr.State([])

        def pos_inputs():
            with gr.Row():
                p = gr.Dropdown(["custom"] + ids, value="rw_aur", label="preset (api.TARGETS)")
                ra = gr.Number(76.956, label="RA (deg)")
                dec = gr.Number(30.401, label="Dec (deg)")
            return p, ra, dec

        def fill(pid):
            ra, dec, det = L.preset_position(pid)
            return (gr.update(), gr.update()) if ra is None else (ra, dec)

        with gr.Tab("1 observations"):
            gr.Markdown("EXPERIMENTAL. Archive metadata for a position (saved listing, or a bounded IRSA query).")
            p1, ra1, dec1 = pos_inputs()
            with gr.Row():
                det1 = gr.Dropdown(["all"] + DETECTORS, value="all", label="detector")
                rows1 = gr.Slider(1, L.MAX_ROWS, value=L.DEFAULT_ROWS, step=1, label="row limit")
            b1 = gr.Button("list observations")
            m1, t1, j1 = gr.Markdown(), gr.Dataframe(interactive=False), gr.JSON()
            p1.change(fill, p1, [ra1, dec1])
            wire(b1, lambda a, d, de, r, n, led: tab_out(L.explore_observations(a, d, de, r, n), led),
                 [ra1, dec1, det1, rows1, net, ledger], [m1, t1, j1, ledger])

        with gr.Tab("2 photometry"):
            gr.Markdown("EXPERIMENTAL wrapper around the production aperture photometry. One position, one exposure.")
            p2, ra2, dec2 = pos_inputs()
            with gr.Row():
                obs2 = gr.Textbox(label="observation id (from tab 1)")
                det2 = gr.Dropdown(["auto"] + DETECTORS, value="auto", label="detector (needed when the id exists for several detectors)")
                src2 = gr.Dropdown(list(L.quality.WAVELENGTH_SOURCES), value=L.quality.DEFAULT_WAVELENGTH_SOURCE,
                                   label="wavelength source")
                size2 = gr.Slider(L.MIN_CUTOUT_DEG, L.MAX_CUTOUT_DEG, value=L.cutouts.DEFAULT_SIZE_DEG, label="cutout size (deg)")
            b2 = gr.Button("measure")
            m2, t2, j2 = gr.Markdown(), gr.Dataframe(interactive=False), gr.JSON()
            p2.change(fill, p2, [ra2, dec2])
            wire(b2, lambda a, d, o, s, z, n, de, led: tab_out(L.production_photometry(a, d, o, s, z, n, de), led),
                 [ra2, dec2, obs2, src2, size2, net, det2, ledger], [m2, t2, j2, ledger])

        with gr.Tab("3 spectral"):
            gr.Markdown("EXPERIMENTAL. Per-exposure aperture photometry against wavelength, with per-point quality flags.")
            p3, ra3, dec3 = pos_inputs()
            with gr.Row():
                det3 = gr.Dropdown(DETECTORS, value="SPHEREx-D1", label="detector")
                n3 = gr.Slider(1, L.MAX_EPOCHS, value=8, step=1, label="first N exposures")
                src3 = gr.Dropdown(list(L.quality.WAVELENGTH_SOURCES), value=L.quality.DEFAULT_WAVELENGTH_SOURCE,
                                   label="wavelength source")
                rows3 = gr.Slider(1, L.MAX_ROWS, value=L.DEFAULT_ROWS, step=1, label="row limit")
            b3 = gr.Button("inspect")
            m3, t3, j3 = gr.Markdown(), gr.Dataframe(interactive=False), gr.JSON()
            p3.change(fill, p3, [ra3, dec3])
            wire(b3, lambda a, d, de, n_, s, r, n, led: tab_out(L.spectral_inspection(a, d, de, n_, s, r, n), led),
                 [ra3, dec3, det3, n3, src3, rows3, net, ledger], [m3, t3, j3, ledger])

        with gr.Tab("4 known objects"):
            gr.Markdown("EXPERIMENTAL. JPL small-body identification (network only) and the scope of a negative match.")
            p4, ra4, dec4 = pos_inputs()
            with gr.Row():
                obs4 = gr.Textbox(label="observation id (optional; gives the time and runs source detection)")
                det4 = gr.Dropdown(["auto"] + DETECTORS, value="auto", label="detector (for the observation id)")
                mjd4 = gr.Number(None, label="MJD (if no observation id)")
                hw4 = gr.Slider(0.005, L.MAX_SB_HALF_WIDTH_DEG, value=0.03, label="box half-width (deg)")
                src4 = gr.Dropdown(list(L.quality.WAVELENGTH_SOURCES), value=L.quality.DEFAULT_WAVELENGTH_SOURCE,
                                   label="wavelength source")
            b4 = gr.Button("check")
            m4, t4, j4 = gr.Markdown(), gr.Dataframe(interactive=False), gr.JSON()
            p4.change(fill, p4, [ra4, dec4])
            wire(b4, lambda a, d, o, mj, h, s, n, de, led: tab_out(L.known_object_diagnostics(a, d, mj, o, h, s, n, de), led),
                 [ra4, dec4, obs4, mjd4, hw4, src4, net, det4, ledger], [m4, t4, j4, ledger])

        with gr.Tab("5 candidates"):
            gr.Markdown("EXPERIMENTAL. Read-only development-field candidate evidence. Candidates are not discoveries.")
            b5a = gr.Button("list candidates")
            cid = gr.Textbox(label="candidate id (hc-...)")
            b5b = gr.Button("show candidate")
            m5, t5, j5 = gr.Markdown(), gr.Dataframe(interactive=False), gr.JSON()
            wire(b5a, lambda led: tab_out(L.list_development_candidates(), led), [ledger], [m5, t5, j5, ledger])
            wire(b5b, lambda c, led: tab_out(L.candidate_detail(c), led), [cid, ledger], [m5, t5, j5, ledger])

        with gr.Tab("6 evidence export"):
            gr.Markdown("A JSON bundle of what was shown in this session: ids, source file sha256, software versions, timestamp.")
            b6 = gr.Button("build bundle")
            f6, s6 = gr.File(label="evidence bundle"), gr.Markdown()
            wire(b6, lambda led: L.export_bundle(led), [ledger], [f6, s6])

        gr.Markdown(f"{L.EXPERIMENTAL_BANNER} {L.NASA_NOTICE}")
    # one job at a time, a short waiting line
    demo.queue(default_concurrency_limit=1, max_size=8)
    return demo


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=7860)
    a = ap.parse_args(argv)
    build_app().launch(server_name=a.host, server_port=a.port, share=False)   # gradio 6 has no show_api argument: its API page stays reachable


if __name__ == "__main__":
    main()
