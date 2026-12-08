"""Download pinned frontend vendor libraries locally for offline-capable rendering."""

from pathlib import Path
import requests

BASE_DIR = Path(__file__).resolve().parent.parent
VENDOR_DIR = BASE_DIR / "app" / "static" / "vendor"

ASSETS = {
    # Bootstrap 5.3.3
    "bootstrap/bootstrap.min.css": "https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css",
    "bootstrap/bootstrap.bundle.min.js": "https://cdn.jsdelivr.net/npm/bootstrap@5.3.3/dist/js/bootstrap.bundle.min.js",
    # Bootstrap Icons 1.11.3
    "bootstrap-icons/bootstrap-icons.min.css": "https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.min.css",
    "bootstrap-icons/fonts/bootstrap-icons.woff2": "https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/fonts/bootstrap-icons.woff2",
    "bootstrap-icons/fonts/bootstrap-icons.woff": "https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/fonts/bootstrap-icons.woff",
    # Lucide 0.454.0
    "lucide/lucide.min.js": "https://cdn.jsdelivr.net/npm/lucide@0.454.0/dist/umd/lucide.min.js",
    # Plotly 2.35.2
    "plotly/plotly.min.js": "https://cdn.jsdelivr.net/npm/plotly.js-dist-min@2.35.2/plotly.min.js",
    # Leaflet 1.9.4 + MarkerCluster 1.5.3
    "leaflet/leaflet.css": "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css",
    "leaflet/leaflet.js": "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js",
    "leaflet/images/marker-icon.png": "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/images/marker-icon.png",
    "leaflet/images/marker-icon-2x.png": "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/images/marker-icon-2x.png",
    "leaflet/images/marker-shadow.png": "https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/images/marker-shadow.png",
    "leaflet/MarkerCluster.css": "https://cdn.jsdelivr.net/npm/leaflet.markercluster@1.5.3/dist/MarkerCluster.css",
    "leaflet/MarkerCluster.Default.css": "https://cdn.jsdelivr.net/npm/leaflet.markercluster@1.5.3/dist/MarkerCluster.Default.css",
    "leaflet/leaflet.markercluster.js": "https://cdn.jsdelivr.net/npm/leaflet.markercluster@1.5.3/dist/leaflet.markercluster.js",
    # AOS 2.3.4
    "aos/aos.css": "https://cdn.jsdelivr.net/npm/aos@2.3.4/dist/aos.css",
    "aos/aos.js": "https://cdn.jsdelivr.net/npm/aos@2.3.4/dist/aos.js",
    # GSAP 3.12.5
    "gsap/gsap.min.js": "https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/gsap.min.js",
    # SweetAlert2 11.14.5
    "sweetalert2/sweetalert2.min.css": "https://cdn.jsdelivr.net/npm/sweetalert2@11.14.5/dist/sweetalert2.min.css",
    "sweetalert2/sweetalert2.all.min.js": "https://cdn.jsdelivr.net/npm/sweetalert2@11.14.5/dist/sweetalert2.all.min.js",
    # Toastify 1.12.0
    "toastify/toastify.min.css": "https://cdn.jsdelivr.net/npm/toastify-js@1.12.0/src/toastify.min.css",
    "toastify/toastify.min.js": "https://cdn.jsdelivr.net/npm/toastify-js@1.12.0/src/toastify.min.js",
    # Flatpickr 4.6.13
    "flatpickr/flatpickr.min.css": "https://cdn.jsdelivr.net/npm/flatpickr@4.6.13/dist/flatpickr.min.css",
    "flatpickr/flatpickr.min.js": "https://cdn.jsdelivr.net/npm/flatpickr@4.6.13/dist/flatpickr.min.js",
    # Tom Select 2.3.1
    "tom-select/tom-select.bootstrap5.min.css": "https://cdn.jsdelivr.net/npm/tom-select@2.3.1/dist/css/tom-select.bootstrap5.min.css",
    "tom-select/tom-select.complete.min.js": "https://cdn.jsdelivr.net/npm/tom-select@2.3.1/dist/js/tom-select.complete.min.js",
    # jQuery 3.7.1 + DataTables 2.1.8
    "datatables/jquery.min.js": "https://cdn.jsdelivr.net/npm/jquery@3.7.1/dist/jquery.min.js",
    "datatables/dataTables.bootstrap5.min.css": "https://cdn.jsdelivr.net/npm/datatables.net-bs5@2.1.8/css/dataTables.bootstrap5.min.css",
    "datatables/dataTables.min.js": "https://cdn.jsdelivr.net/npm/datatables.net@2.1.8/js/dataTables.min.js",
    "datatables/dataTables.bootstrap5.min.js": "https://cdn.jsdelivr.net/npm/datatables.net-bs5@2.1.8/js/dataTables.bootstrap5.min.js",
    # CountUp 2.8.0
    "countup/countUp.umd.js": "https://cdn.jsdelivr.net/npm/countup.js@2.8.0/dist/countUp.umd.js",
    # Popper + Tippy 6.3.7
    "tippy/popper.min.js": "https://cdn.jsdelivr.net/npm/@popperjs/core@2.11.8/dist/umd/popper.min.js",
    "tippy/tippy-bundle.umd.min.js": "https://cdn.jsdelivr.net/npm/tippy.js@6.3.7/dist/tippy-bundle.umd.min.js",
    "tippy/tippy.css": "https://cdn.jsdelivr.net/npm/tippy.js@6.3.7/dist/tippy.css",
    # Swiper 11.1.14
    "swiper/swiper-bundle.min.css": "https://cdn.jsdelivr.net/npm/swiper@11.1.14/swiper-bundle.min.css",
    "swiper/swiper-bundle.min.js": "https://cdn.jsdelivr.net/npm/swiper@11.1.14/swiper-bundle.min.js",
}


def main() -> None:
    VENDOR_DIR.mkdir(parents=True, exist_ok=True)
    for rel_path, url in ASSETS.items():
        dest = VENDOR_DIR / rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists() and dest.stat().st_size > 0:
            print(f"OK (cached): {rel_path}")
            continue
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
        dest.write_bytes(resp.content)
        print(f"Downloaded: {rel_path} ({len(resp.content)} bytes)")


if __name__ == "__main__":
    main()
