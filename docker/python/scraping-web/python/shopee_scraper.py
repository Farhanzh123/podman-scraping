import sys
import json
import time
import random
import urllib.parse
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

# Default Affiliate ID
DEFAULT_AFFILIATE_ID = "11316621772"
CHROMEDRIVER_PATH = "/app/scraping-web/python/bin/chromedriver-157"


def generate_shopee_product_url(shop_id, item_id):
    """
    Membuat URL Produk Shopee dengan format standar:
    https://shopee.co.id/product/{shop_id}/{item_id}
    """
    return f"https://shopee.co.id/product/{shop_id}/{item_id}"


def convert_to_shopee_affiliate(product_url: str, affiliate_id: str) -> str:
    """
    Mengonversi URL produk Shopee biasa menjadi URL Affiliate menggunakan endpoint an_redir.
    """
    clean_affiliate_id = str(affiliate_id).replace("an_", "").strip()
    encoded_url = urllib.parse.quote(product_url, safe="")
    return f"https://s.shopee.co.id/an_redir?origin_link={encoded_url}&affiliate_id={clean_affiliate_id}"


def run_scraping_process(keyword, limit_target, affiliate_id=DEFAULT_AFFILIATE_ID):
    options = Options()
    options.add_experimental_option("debuggerAddress", "127.0.0.1:9223")

    try:
        service = Service(CHROMEDRIVER_PATH)
        driver = webdriver.Chrome(service=service, options=options)
    except Exception as e:
        print(f"ERROR_DRIVER_INIT: {e}", file=sys.stderr)
        print(json.dumps([]))
        return

    try:
        # 1. Pastikan tab berada di domain utama Shopee sebelum memanggil API
        current_url = driver.current_url.lower()
        if "shopee.co.id" not in current_url:
            driver.get("https://shopee.co.id")
            time.sleep(2)

        # Injeksi interceptor fetch via CDP agar otomatis aktif pada setiap navigasi driver.get()
        try:
            driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {
                'source': """
                    window.__captured_pdp = null;
                    const originalFetch = window.fetch;
                    window.fetch = async function(...args) {
                        const response = await originalFetch.apply(this, args);
                        const url = args[0];
                        if (typeof url === 'string' && url.includes('pdp/get_pc')) {
                            try {
                                const clone = response.clone();
                                window.__captured_pdp = await clone.json();
                            } catch(e) {}
                        }
                        return response;
                    };
                """
            })
        except Exception as e:
            print(f"ERROR_CDP_INJECT: {e}", file=sys.stderr)

        # 2. Fetch API Search
        extra_params_encoded = urllib.parse.quote(json.dumps({
            "global_search_session_id": "gs-869174e1-79ee-46b1-9ab2-1b447242ca0c",
            "search_session_id": "ss-22ba877e-a1bf-45ab-8a84-b5c317dc79f2"
        }))

        search_api_url = (
            f"https://shopee.co.id/api/v4/search/search_items?"
            f"by=relevancy&extra_params={extra_params_encoded}&keyword={urllib.parse.quote(keyword)}&"
            f"limit={limit_target}&newest=0&order=desc&page_type=search&"
            f"scenario=PAGE_GLOBAL_SEARCH&source=SRP&version=2"
        )

        js_search = f'return fetch("{search_api_url}").then(r => r.json()).then(d => JSON.stringify(d));'
        raw_search = driver.execute_script(js_search)

        if not raw_search:
            print("WARN_EMPTY_RAW_SEARCH: execute_script mengembalikan data kosong.", file=sys.stderr)
            print(json.dumps([]))
            return


        search_json = json.loads(raw_search)
        items = search_json.get("items", [])

        if not items:
            print(
                f"WARN_NO_ITEMS: keys={list(search_json.keys()) if isinstance(search_json, dict) else type(search_json)}",
                file=sys.stderr,
            )
            print(json.dumps([]))
            return

        daftar_produk = []
        for index, item in enumerate(items):
            base = item.get("item_basic") if item.get("item_basic") else item
            item_id = base.get("itemid")
            shop_id = base.get("shopid")

            if not item_id or not shop_id:
                continue

            judul = base.get("name", "Tanpa Judul")
            raw_image = base.get("image", "")
            image_url = f"https://down-id.img.susercontent.com/file/{raw_image}" if raw_image else None

            # Harga dari API search dalam format raw
            harga_raw = base.get("price", 0)
            harga = int(harga_raw / 100000) if harga_raw > 0 else 0

            terjual = base.get("historical_sold", 0) or base.get("sold", 0)

            # Rating Produk
            item_rating = base.get("item_rating", {})
            rating_produk = float(item_rating.get("rating_star", 0.0)) if isinstance(item_rating, dict) else 0.0

            # Total Ulasan Produk
            rating_count_arr = item_rating.get("rating_count", [0]) if isinstance(item_rating, dict) else [0]
            total_ulasan_produk = sum(rating_count_arr) if isinstance(rating_count_arr, list) else 0

            # Informasi Toko dasar dari data search
            nama_toko = base.get("shop_name", "Toko Tidak Diketahui")

            url_asli = generate_shopee_product_url(shop_id, item_id)
            url_afiliasi = convert_to_shopee_affiliate(url_asli, affiliate_id)

            spesifikasi = {}
            deskripsi = ""

            # 3. Kunjungi halaman produk HANYA untuk 3 PRODUK TERATAS (index 0, 1, 2)
            if index < 3:
                try:
                    if index > 0:
                        time.sleep(random.uniform(2.0, 3.0))  # Jeda natural antar kunjungan

                    # Reset penampung data tangkapan sebelumnya
                    driver.execute_script("window.__captured_pdp = null;")

                    # Kunjungi halaman (Browser otomatis melakukan request get_pc sendiri secara natural)
                    driver.get(url_asli)
                    time.sleep(3.5)  # Tunggu agar halaman selesai merender dan request tertangkap

                    # Ambil data JSON dari hasil tangkapan otomatis request get_pc browser
                    pdp_res = driver.execute_script("return window.__captured_pdp;")

                    if pdp_res and pdp_res.get("data") and pdp_res["data"].get("item"):
                        itemData = pdp_res["data"]["item"]

                        # Ambil deskripsi asli dari struktur get_pc
                        deskripsi = itemData.get("description", "")

                        # Ambil spesifikasi (attributes) asli dari struktur get_pc
                        attributes = itemData.get("attributes") or itemData.get("product_attributes") or []
                        if isinstance(attributes, list):
                            for attr in attributes:
                                if isinstance(attr, dict) and attr.get("name") and attr.get("value"):
                                    spesifikasi[attr["name"]] = attr["value"]
                except Exception as e:
                    print(f"WARN_PDP_DETAIL (index={index}, item_id={item_id}): {e}", file=sys.stderr)

            daftar_produk.append({
                "item_id": str(item_id),
                "shop_id": str(shop_id),
                "judul": judul,
                "harga": harga,
                "terjual": terjual,
                "image_url": image_url,
                "rating_produk": round(rating_produk, 1),
                "total_ulasan_produk": total_ulasan_produk,
                "spesifikasi": spesifikasi,
                "deskripsi": deskripsi,
                "toko": nama_toko,
                "rating_toko": 0.0,
                "total_ulasan_toko": 0,
                "url_asli": url_asli,
                "url_afiliasi": url_afiliasi
            })

        print(json.dumps(daftar_produk, ensure_ascii=False))

    except Exception as e:
        print(f"ERROR_SCRAPING_PROCESS: {e}", file=sys.stderr)
        print(json.dumps([]))


if __name__ == "__main__":
    keyword_input = sys.argv[1] if len(sys.argv) > 1 else "ram ddr4"
    limit_input = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    affiliate_input = sys.argv[3] if len(sys.argv) > 3 else DEFAULT_AFFILIATE_ID

    run_scraping_process(keyword_input, limit_input, affiliate_input)
