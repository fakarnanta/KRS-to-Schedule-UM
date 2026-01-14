import streamlit as st
import pdfplumber
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
import io
import re
import random

st.set_page_config(page_title="Jadwal UM Estetik", layout="centered", page_icon="📅")

JAM_REGULER = {
    1:  ("07.00", "07.50"),
    2:  ("07.50", "08.40"),
    3:  ("08.45", "09.35"),
    4:  ("09.35", "10.25"),
    5:  ("10.30", "11.20"),
    6:  ("11.20", "12.10"),
    7:  ("13.10", "14.00"),
    8:  ("14.00", "14.50"),
    9:  ("14.55", "15.45"),
    10: ("15.45", "16.35"),
    11: ("18.15", "19.05"),
    12: ("19.05", "19.55")
}

def convert_jam_ke_waktu(jam_str):
  
    try:
        clean_nums = re.findall(r'\d+', jam_str)
        if not clean_nums:
            return jam_str 
        
        start_idx = int(clean_nums[0])
        end_idx = int(clean_nums[-1])
        start_time = JAM_REGULER.get(start_idx, ("??.??", "??.??"))[0]
        end_time = JAM_REGULER.get(end_idx, ("??.??", "??.??"))[1]
        
        return f"{start_time} - {end_time}"
    except:
        return jam_str
    
def extract_schedule(text):
    # 1. Pisahkan Header dan Tabel Bawah
    parts = text.split("Jadwal Kuliah")
    
    if len(parts) > 1:
        top_section = parts[0]      
        bottom_section = parts[1]   
    else:
        top_section = "" # Jika tidak ada pemisah, asumsikan semuanya adalah jadwal
        bottom_section = text

    # 2. Ambil Info Mahasiswa
    nama = re.search(r"NAMA\s*:\s*([A-Z\s.,]+)", top_section)
    nim = re.search(r"NIM\s*-\s*KELAS\s*:\s*(\d+)", top_section)
    
    # Fallback pencarian nama jika format header beda
    if not nama:
        # Coba cari pola baris NAMA tanpa "NAMA :"
        nama = re.search(r"\n([A-Z\s.,]+)\nSemester", top_section, re.IGNORECASE)

    nama_clean = nama.group(1).strip().title() if nama else "Mahasiswa UM"
    
    student_info = {
        "nama": nama_clean,
        "nim": nim.group(1).strip() if nim else "-",
    }

    # 3. Mapping Kode MK -> Nama MK (Dari tabel atas/Rencana Studi)
    mk_map = {}
    # Regex ini mencari baris: KODE [spasi] NAMA MATKUL [spasi] ANGKA(SKS)
    raw_top_matches = re.findall(r"([A-Z]{3,4}\d+)\s+(.+?)(?=\s+\d)", top_section)

    for code, raw_name in raw_top_matches:
        clean_name = re.sub(r'\s+', ' ', raw_name).strip()
        # Bersihkan kode offering jika nyangkut di tabel atas (misal: "Aljabar A")
        clean_name = re.sub(r'\s+[A-Z0-9]{1,4}$', '', clean_name).strip()
        mk_map[code] = clean_name

    # 4. Parsing Jadwal (Tabel Bawah)
    # Ini bagian paling penting. Kita ambil teks di antara KODE dan HARI.
    anchor_pattern = r"([A-Z]{3,4}\d+)(.*?)(Senin|Selasa|Rabu|Kamis|Jumat|Sabtu|Minggu).*?(\d+\s*-\s*\d+).*?([A-Z]\d{1,2}[.-]\d{3})"
    
    final_rows = []
    
    for match in re.finditer(anchor_pattern, bottom_section, re.IGNORECASE | re.DOTALL):
        code = match.group(1)
        raw_middle = match.group(2).strip() # Isinya: "Nama Matkul + Kode Offering"
        hari = match.group(3)
        jam_raw = match.group(4).replace(" ", "") 
        ruang = match.group(5)
        
        # LOGIKA PENENTUAN NAMA (DIPERBAIKI)
        if code in mk_map:
            # Jika ada di tabel atas, pakai itu (biasanya lebih bersih)
            mk_name = mk_map[code]
        else:
            # Jika tidak ada di tabel atas, proses raw_middle
            clean_raw = re.sub(r'\s+', ' ', raw_middle)
            
            # HAPUS KODE OFFERING di Akhir Kalimat
            # Mengubah {1,3} menjadi {1,5} agar "09HB" (4 chars) ikut terhapus
            # Regex: Hapus spasi + 1 s/d 5 karakter alphanumeric di ujung string
            mk_name = re.sub(r'\s+[A-Z0-9]{1,5}$', '', clean_raw).strip()
            
            # Fallback terakhir jika regex menghapus semua nama
            if len(mk_name) < 3: 
                mk_name = clean_raw

        try:
            waktu_real = convert_jam_ke_waktu(jam_raw)
        except:
            waktu_real = jam_raw

        final_rows.append({
            "Hari": hari.upper(),
            "Jam Ke": jam_raw,   
            "Pukul": waktu_real,  
            "Mata Kuliah": mk_name,
            "Ruang": ruang
        })

    hari_order = {"SENIN":1, "SELASA":2, "RABU":3, "KAMIS":4, "JUMAT":5, "SABTU":6, "MINGGU":7}
    
    if final_rows:
        df = pd.DataFrame(final_rows)
        df = df.drop_duplicates(subset=['Hari', 'Jam Ke', 'Mata Kuliah'])
        
        df['Hari_Sort'] = df['Hari'].map(hari_order)
        df['Jam_Sort'] = df['Jam Ke'].apply(lambda x: int(x.split('-')[0]) if '-' in x else 0)
        
        df = df.sort_values(by=['Hari_Sort', 'Jam_Sort']).drop(['Hari_Sort', 'Jam_Sort'], axis=1)
        
        return student_info, df
    else:
        return student_info, pd.DataFrame()
    
def parse_time_to_float(time_str):
    if not time_str: return 0.0
    try:
        # Ganti titik dua (:) jadi titik (.) untuk jaga-jaga
        t = str(time_str).strip().replace(":", ".")
        parts = t.split(".")
        hour = int(parts[0])
        minute = int(parts[1]) if len(parts) > 1 else 0
        return hour + (minute / 60.0)
    except (ValueError, IndexError):
        return 0.0
def generate_aesthetic_image(df, info, font_reg="PlusJakartaSans-Regular.ttf", font_bold="PlusJakartaSans-Bold.ttf"):
    IMG_WIDTH = 1200
    HEADER_HEIGHT = 150
    START_HOUR = 7   
    END_HOUR = 21    
    
    PX_PER_HOUR = 80
    GRID_HEIGHT = (END_HOUR - START_HOUR) * PX_PER_HOUR
    IMG_HEIGHT = HEADER_HEIGHT + GRID_HEIGHT + 50 

    # Layout Kolom Hari
    DAYS = ["SENIN", "SELASA", "RABU", "KAMIS", "JUMAT"]
    LEFT_MARGIN = 100 
    COL_WIDTH = (IMG_WIDTH - LEFT_MARGIN - 50) / len(DAYS)

    # Warna Palette
    COLORS = [
        (254, 240, 138), (186, 230, 253), (251, 207, 232), 
        (187, 247, 208), (221, 214, 254), (253, 186, 116)
    ]
    
    img = Image.new("RGB", (int(IMG_WIDTH), int(IMG_HEIGHT)), "white")
    draw = ImageDraw.Draw(img)

    # LOAD FONT (Fallback ke default jika font file tidak ada)
    try:
        font_header = ImageFont.truetype(font_bold, 32)
        font_sub = ImageFont.truetype(font_reg, 20)
        font_day = ImageFont.truetype(font_bold, 18)
        font_time = ImageFont.truetype(font_reg, 14)
        font_block_title = ImageFont.truetype(font_bold, 14)
        font_block_desc = ImageFont.truetype(font_reg, 12)
    except:
        font_header = font_sub = font_day = font_time = font_block_title = font_block_desc = ImageFont.load_default()

    # --- GAMBAR GRID & JAM ---
    grid_start_y = HEADER_HEIGHT

    for h in range(START_HOUR, END_HOUR + 1):
        y_pos = grid_start_y + (h - START_HOUR) * PX_PER_HOUR
        draw.line([LEFT_MARGIN, y_pos, IMG_WIDTH - 50, y_pos], fill=(226, 232, 240), width=1)
        time_label = f"{h:02}.00"
        w_text = draw.textlength(time_label, font=font_time)
        draw.text((LEFT_MARGIN - w_text - 15, y_pos - 7), time_label, font=font_time, fill=(148, 163, 184))

    for i, day in enumerate(DAYS):
        x_start = LEFT_MARGIN + (i * COL_WIDTH)
        draw.text((x_start + 10, grid_start_y - 30), day, font=font_day, fill=(51, 65, 85))
        draw.line([x_start, grid_start_y, x_start, grid_start_y + GRID_HEIGHT], fill=(226, 232, 240), width=1)

    draw.line([IMG_WIDTH - 50, grid_start_y, IMG_WIDTH - 50, grid_start_y + GRID_HEIGHT], fill=(226, 232, 240), width=1)

    # --- GAMBAR BLOK JADWAL ---
    day_map = {d: i for i, d in enumerate(DAYS)}
    
    for idx, row in df.iterrows():
        hari_raw = row["Hari"].upper().strip()
        
        # Cek apakah hari valid
        if hari_raw not in day_map:
            print(f"DEBUG: Hari '{hari_raw}' tidak dikenali.") 
            continue
            
        col_idx = day_map[hari_raw]
        waktu_str = str(row["Pukul"]) # Pastikan jadi string
        
        # LOGIKA PARSING WAKTU YANG LEBIH KUAT
        try:
            # Hapus spasi, lalu split berdasarkan "-"
            parts = waktu_str.replace(" ", "").split("-")
            if len(parts) != 2:
                print(f"DEBUG: Format waktu salah '{waktu_str}' untuk {row['Mata Kuliah']}")
                continue
                
            start_str, end_str = parts
            start_float = parse_time_to_float(start_str)
            end_float = parse_time_to_float(end_str)
            
            # Jika durasi 0 atau negatif, skip
            if end_float <= start_float: continue

        except Exception as e: 
            print(f"DEBUG Error parsing waktu: {e}")
            continue 

        # Koordinat Kotak
        x = LEFT_MARGIN + (col_idx * COL_WIDTH) + 2
        box_width = COL_WIDTH - 4
        y_top = grid_start_y + (start_float - START_HOUR) * PX_PER_HOUR
        duration = end_float - start_float
        box_height = duration * PX_PER_HOUR
        
        color = COLORS[idx % len(COLORS)]
        
        # Gambar Kotak
        if hasattr(draw, "rounded_rectangle"):
            draw.rounded_rectangle([x, y_top, x + box_width, y_top + box_height], radius=10, fill=color)
        else:
            draw.rectangle([x, y_top, x + box_width, y_top + box_height], fill=color)
        
        # Gambar Teks (Matkul)
        mk_name = row["Mata Kuliah"]
        
        # Logic wrap text sederhana (biar tidak kepotong jelek)
        limit_char = 20
        if len(mk_name) > limit_char:
            split_idx = mk_name.rfind(" ", 0, limit_char)
            if split_idx == -1: split_idx = limit_char
            line1 = mk_name[:split_idx]
            line2 = mk_name[split_idx:].strip()
            draw.text((x + 10, y_top + 10), line1, font=font_block_title, fill=(50, 50, 50))
            draw.text((x + 10, y_top + 28), line2, font=font_block_title, fill=(50, 50, 50))
            offset_desc = 48
        else:
            draw.text((x + 10, y_top + 10), mk_name, font=font_block_title, fill=(50, 50, 50))
            offset_desc = 30
            
        # Info Tambahan
        info_txt = f"{waktu_str}\n{row['Ruang']}"
        draw.text((x + 10, y_top + offset_desc), info_txt, font=font_block_desc, fill=(80, 80, 80))

    return img

# MAIN APP

st.title("KRS to Jadwal UM")
st.markdown("""
<style>
    .stAlert { border-radius: 10px; }
    /* Biar tombolnya agak menonjol */
    .stButton button {
        width: 100%;
        border-radius: 8px;
        font-weight: bold;
    }
</style>
""", unsafe_allow_html=True)

st.write("Tinggal upload KRS dan edit kalo perlu.")

uploaded_file = st.file_uploader("Upload File PDF", type="pdf")

if uploaded_file:
    with pdfplumber.open(uploaded_file) as pdf:
        full_text = "\n".join([p.extract_text() or "" for p in pdf.pages])

    if full_text:
        info, df = extract_schedule(full_text)
        
        if not df.empty:
            st.success(f"Berhasil memproses jadwal untuk: **{info['nama']}**")
            
            # --- TABEL EDITOR ---
            st.info("👇 Kamu bisa ubah Nama Matkul, Jam, atau Ruang di tabel ini.")
            edited_df = st.data_editor(
                df[['Hari', 'Pukul', 'Mata Kuliah', 'Ruang']], 
                use_container_width=True,
                hide_index=True,
                num_rows="dynamic",
                key="editor_jadwal" # Penting: Key agar state tidak reset
            )
            
            # --- TOMBOL GENERATE ULANG ---
            # Sebenarnya edit tabel otomatis update, tapi tombol ini memaksa script rerun
            # berguna untuk memastikan fokus lepas dari tabel dan gambar ter-refresh.
            if st.button("Update Gambar"):
                st.rerun()

            st.write("---")
            st.subheader("Preview Gambar")
            
            # --- GENERATE GAMBAR ---
            # Kita gunakan st.spinner biar terlihat ada proses loading
            with st.spinner("Sabar.."):
                img = generate_aesthetic_image(edited_df, info)
                
            st.image(img, caption="Preview Jadwal", use_container_width=True)
            
            # --- TOMBOL DOWNLOAD ---
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            
            col1, col2 = st.columns([1, 2])
            with col1:
                st.download_button(
                    label="Download (.PNG)",
                    data=buf.getvalue(),
                    file_name=f"Jadwal_Kuliah_{info['nama'].replace(' ', '_')}.png",
                    mime="image/png",
                    type="primary",
                    use_container_width=True
                )
            
        else:
            st.error("Gagal mendeteksi jadwal. Pastikan format PDF KRS sesuai standar UM.")
