import streamlit as st
from googleapiclient.discovery import build
from youtube_transcript_api import YouTubeTranscriptApi
from deep_translator import GoogleTranslator
import pandas as pd
from datetime import datetime
import os
import csv
import yt_dlp
import re
import time

# -----------------------------------------------------------------------------
# 1. 설정 (Configuration)
# -----------------------------------------------------------------------------
st.set_page_config(page_title="유튜브 벤치마킹 툴 V8.0 (Scale-Up)", layout="wide")

HISTORY_FILE = "youtube_history.csv"   # 대본 저장용
VIDEO_CACHE_FILE = "video_list_cache.csv" # 영상 리스트 저장용 (새로 추가됨)
COOKIE_FILE = "cookies.txt" 

# [채널 리스트]
CHANNEL_DICT = {
    "스터디코드 (조남호)": "UCNpYdUKMRScgFuoUiTq6RrA",
    "Better Than Yesterday": "UCpExuV8qJMfCaSQNL1YG6bQ",
    "사물궁이 잡학지식": "UC7F6UDq3gykPZHWRhrj_BDw",
    "Psych2Go Korea": "UCkJEpR7JmS36tajD34Gp4VA",
    "Koi": "UCBX_-ls-dXuhFNSWSXcHrTA",
    "Justin Sung": "UC2Zs9v2hL2qZZ7vsAENsg4w",
    "1분만": "UCM31rBPQdifQKUmBKtwVqBg",
    "잼킥": "UCLctTGJKoYfrok4dKWq5EsA",
    "법코트": "UC3_v-QSTDNjgj7PpeTFi7mA",
    "식봉이": "UCE0QvSFQpcQEF7tyhRrryTA",
    "지식맵": "UCAeOzapdeQRG6oWcChv5uRQ",
    "뚝딱상식뚝배기": "UCAIMfhYpcQ7bI1fRQqQT1Dw",
    "방구석지구촌": "UCXPOR4gQVDrGXPf3_JEmcRw",
    "지우멍": "UCYlNqPqTPZVanY4mP8sDXnw",
    "웃음충전소": "UC9C54LKW5r6mHFnLQksJxkQ",
    "자체공감": "UCvgDqf0HGK58p3pRmCGOWRg",
    "이슈붕": "UCknx4XQhA-b97lPxVgNYBng",
    "콕콕콕": "UCMMwXoKB9aV5RKNnQ5jgknw",
    "이윤규 변호사": "UCnoMoEViyPVWsKch6X-N61w",
    "공부의신 강성태": "UCsLgKKiv8kDDGy1stC8BxVA",
    "라이프해커 자청": "UCONUFWDbb9Y338NVLGQid3Q",
    "사오TV": "UC8WehOwMTO72Yr6erErwpdA",
    "너진똑 (인사이트)": "UCA4ZUofyfHIk-qXlAQQV5Hg",
    "1분과학": "UCFOixeB9gbedVi6uwnsfHMQ",
    "장동선의 궁금한 뇌": "UCI3mHMt-wivlZ3LS_1KiPHQ",
    "놀면서 배우는 심리학": "UCONTlrUj5pVn7LammlleLJg",
    "닥터프렌즈": "UCVfLNEch9YxD4tX1L-crkMQ",
    "Andrew Huberman (뇌과학)": "UC2D2CMWXMOVWx7giW1n3LIg",
    "Ali Abdaal (생산성)": "UCoOae5nYA7VqaXzerajD0lg",
    "The Art of Improvement": "UCtYzVCmNxrshH4_bPO_-Y-A", 
    "Better Ideas": "UCtUId5WFnN82GdDy7DgaQ7w",
    "Kurzgesagt (쿠르츠게작트)": "UCsXVk37bltHxD1rDPwtNM8Q",
    "Thomas Frank (공부법)": "UCG-KntY7aVnIGXYEBQvmBAQ",
    "Veritasium (과학)": "UCHnyfMqiRRG1u-2MsSQLbXA", 
    "체인지 그라운드": "UCtfGLmp6xMwvPoYpI-A5Kdg",
    "주언규 (구 신사임당)": "UCo3Qy41yS1ATrHm_-iIe3Mw",
    "책그림": "UCOock_9qHke843-hGjnVYHQ"
}

# -----------------------------------------------------------------------------
# 2. 데이터 저장/로드 로직 (Caching System)
# -----------------------------------------------------------------------------

def save_to_history(channel, title, date, views, video_id, transcript):
    """대본 히스토리 저장"""
    file_exists = os.path.isfile(HISTORY_FILE)
    with open(HISTORY_FILE, mode='a', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(['Save_Date', 'Channel', 'Title', 'Publish_Date', 'Views', 'Video_ID', 'Transcript'])
        writer.writerow([
            datetime.now().strftime("%Y-%m-%d %H:%M"), channel, title, date, views, video_id, transcript
        ])

def load_history():
    if os.path.isfile(HISTORY_FILE):
        return pd.read_csv(HISTORY_FILE)
    return pd.DataFrame()

def load_video_cache(channel_id):
    """저장된 영상 리스트 불러오기"""
    if not os.path.isfile(VIDEO_CACHE_FILE):
        return []
    
    try:
        df = pd.read_csv(VIDEO_CACHE_FILE)
        # 해당 채널의 데이터만 필터링
        channel_data = df[df['channel_id'] == channel_id].to_dict('records')
        return channel_data
    except Exception:
        return []

def save_video_cache(new_videos, channel_id):
    """새로 불러온 영상 리스트를 CSV에 업데이트 (기존 데이터 덮어쓰기)"""
    # 1. 기존 파일이 있으면 읽어옴
    if os.path.isfile(VIDEO_CACHE_FILE):
        df = pd.read_csv(VIDEO_CACHE_FILE)
        # 현재 채널의 기존 데이터 삭제 (새로 업데이트할 것이므로)
        df = df[df['channel_id'] != channel_id]
    else:
        df = pd.DataFrame()
    
    # 2. 새 데이터 프레임 생성
    new_df = pd.DataFrame(new_videos)
    # 채널 ID 컬럼 추가 (식별용)
    new_df['channel_id'] = channel_id
    
    # 3. 합치기
    final_df = pd.concat([df, new_df], ignore_index=True)
    
    # 4. 저장
    final_df.to_csv(VIDEO_CACHE_FILE, index=False, encoding='utf-8-sig')

# -----------------------------------------------------------------------------
# 3. 핵심 로직 (API Pagination & yt-dlp)
# -----------------------------------------------------------------------------

def translate_text(text):
    try:
        return GoogleTranslator(source='auto', target='ko').translate(text)
    except Exception:
        return text

def fetch_videos_from_api(youtube, channel_id, limit=300):
    """
    [V8.0] 페이지네이션을 이용한 대량 수집 함수
    """
    try:
        # 1. 업로드 재생목록 ID 찾기
        channel_response = youtube.channels().list(id=channel_id, part='contentDetails').execute()
        if not channel_response.get('items'):
            return [], "채널을 찾을 수 없습니다."
            
        uploads_playlist_id = channel_response['items'][0]['contentDetails']['relatedPlaylists']['uploads']
        
        all_videos = []
        next_page_token = None
        
        # 진행률 표시 바
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        fetched_count = 0
        
        while fetched_count < limit:
            # 2. 재생목록에서 영상 ID 가져오기 (50개씩)
            playlist_req = youtube.playlistItems().list(
                playlistId=uploads_playlist_id,
                part='snippet',
                maxResults=50,
                pageToken=next_page_token
            )
            playlist_resp = playlist_req.execute()
            
            video_ids = []
            temp_items = []
            
            for item in playlist_resp.get('items', []):
                vid = item['snippet']['resourceId']['videoId']
                video_ids.append(vid)
                temp_items.append({
                    'video_id': vid,
                    'original_title': item['snippet']['title'],
                    'publish_date': item['snippet']['publishedAt'][:10],
                    'thumbnail': item['snippet']['thumbnails']['high']['url']
                })
            
            if not video_ids:
                break
                
            # 3. 영상 세부 통계(조회수) 가져오기
            stats_req = youtube.videos().list(
                part="statistics",
                id=','.join(video_ids)
            )
            stats_resp = stats_req.execute()
            
            # 통계 데이터 매핑
            stats_map = {item['id']: int(item['statistics'].get('viewCount', 0)) for item in stats_resp.get('items', [])}
            
            # 데이터 합치기
            for item in temp_items:
                item['views'] = stats_map.get(item['video_id'], 0)
                # 제목 번역 (너무 많으면 느려지므로, 화면에 표시할 때 하거나 여기서 함)
                # 속도를 위해 여기서는 원본만 저장하고, 표출 시 번역 권장
                item['title_display'] = item['original_title'] 
                all_videos.append(item)
            
            fetched_count += len(video_ids)
            status_text.text(f"데이터 수집 중... ({fetched_count}/{limit}개)")
            progress_bar.progress(min(fetched_count / limit, 1.0))
            
            # 다음 페이지 확인
            next_page_token = playlist_resp.get('nextPageToken')
            if not next_page_token:
                break
                
        progress_bar.empty()
        status_text.empty()
        
        # 날짜순 정렬 (최신순)
        all_videos.sort(key=lambda x: x['publish_date'], reverse=True)
        return all_videos, None

    except Exception as e:
        return [], str(e)

def clean_vtt_text(vtt_content):
    lines = vtt_content.splitlines()
    text_lines = []
    seen = set()
    for line in lines:
        if '-->' in line or line.strip() in ['', 'WEBVTT']: continue
        clean = re.sub(r'<[^>]+>', '', line).strip()
        if clean and clean not in seen:
            text_lines.append(clean)
            seen.add(clean)
    return " ".join(text_lines)

def get_transcript_ultimate(video_id):
    cookies_path = COOKIE_FILE if os.path.isfile(COOKIE_FILE) else None
    
    # 1. API 시도
    try:
        t_list = YouTubeTranscriptApi.list_transcripts(video_id, cookies=cookies_path)
        target = None
        try: target = t_list.find_transcript(['ko'])
        except:
            try: target = t_list.find_transcript(['en'])
            except:
                try: target = t_list.find_generated_transcript(['ko', 'en'])
                except: target = next(iter(t_list))
        
        if target:
            full = " ".join([x['text'] for x in target.fetch()])
            return f"[Source: API] [Lang: {target.language_code}]\n\n{full}"
    except Exception: pass

    # 2. yt-dlp 시도
    try:
        temp_name = f"temp_{video_id}"
        opts = {
            'skip_download': True, 'writesubtitles': True, 'writeautomaticsub': True,
            'subtitleslangs': ['ko', 'en'], 'outtmpl': temp_name, 'quiet': True,
            'cookiefile': cookies_path
        }
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([f"https://www.youtube.com/watch?v={video_id}"])
            
        found_file = None
        for f in os.listdir('.'):
            if f.startswith(temp_name) and f.endswith('.vtt'):
                found_file = f
                break
        
        if found_file:
            with open(found_file, 'r', encoding='utf-8') as f:
                content = f.read()
            os.remove(found_file)
            return f"[Source: yt-dlp]\n\n{clean_vtt_text(content)}"
        return "❌ 자막 없음 (yt-dlp 실패)"
    except Exception as e:
        return f"🚫 에러: {str(e)}"

# -----------------------------------------------------------------------------
# 4. UI 구성
# -----------------------------------------------------------------------------
st.sidebar.title("⚙️ 설정")
raw_api_key = st.sidebar.text_input("YouTube API Key", type="password")
api_key = raw_api_key.strip() if raw_api_key else None

# 수집 개수 설정 슬라이더
fetch_limit = st.sidebar.slider("수집할 영상 개수 (최대)", 50, 500, 300, step=50)

st.sidebar.divider()
if os.path.isfile(COOKIE_FILE):
    st.sidebar.success("🍪 쿠키 파일 적용됨")
else:
    st.sidebar.warning("🍪 쿠키 파일 없음")

st.sidebar.info(f"📂 영상 리스트는 '{VIDEO_CACHE_FILE}'에 자동 저장됩니다.")

tab1, tab2 = st.tabs(["🔍 최신 영상 분석", "📂 저장된 기록 (History)"])

# === [TAB 1] 영상 분석 ===
with tab1:
    # 채널 선택
    target_channel_name = st.selectbox("분석할 채널 선택", list(CHANNEL_DICT.keys()))
    target_channel_id = CHANNEL_DICT[target_channel_name]
    
    st.title(f"📺 {target_channel_name}")

    # [로드 로직 1] 캐시 확인
    cached_videos = load_video_cache(target_channel_id)
    
    # 세션에 데이터가 없으면 캐시된 데이터로 초기화
    if 'videos_v8' not in st.session_state:
        st.session_state['videos_v8'] = cached_videos

    # [버튼] 새로고침 (API 호출)
    col1, col2 = st.columns([1, 4])
    with col1:
        if api_key:
            if st.button("🔄 최신 데이터 불러오기 (API)"):
                with st.spinner(f"최신 영상 {fetch_limit}개를 수집 중입니다..."):
                    youtube = build('youtube', 'v3', developerKey=api_key)
                    new_videos, error = fetch_videos_from_api(youtube, target_channel_id, limit=fetch_limit)
                    
                    if error:
                        st.error(f"실패: {error}")
                    else:
                        st.success(f"{len(new_videos)}개 수집 완료 및 저장됨!")
                        # 캐시 파일에 저장
                        save_video_cache(new_videos, target_channel_id)
                        # 세션 업데이트
                        st.session_state['videos_v8'] = new_videos
                        st.rerun()
        else:
            st.warning("API Key 필요")
            
    with col2:
        if cached_videos:
            st.caption(f"✅ 저장된 데이터 로드됨 ({len(cached_videos)}개)")
        else:
            st.caption("저장된 데이터 없음. API로 불러오세요.")

    st.divider()

    # [리스트 표시]
    current_videos = st.session_state.get('videos_v8', [])
    
    if current_videos:
        # 페이지네이션 (화면에 너무 많이 뿌리면 느리니까 10개씩)
        # 하지만 스크롤이 편하다면 전체 표시. 여기서는 300개 다 뿌리면 느릴 수 있으니 상위 50개만 먼저 보여주고 더보기? 
        # Streamlit은 렌더링이 느릴 수 있으므로 50개까지만 권장하지만, 일단 다 뿌립니다.
        
        # 리스트가 많을 경우 검색 기능 추가
        search_query = st.text_input("제목 검색", placeholder="관심 키워드 검색...")
        
        for vid in current_videos:
            if search_query and search_query not in vid['original_title']:
                continue
                
            with st.expander(f"[{vid['publish_date']}] {vid['original_title']}"):
                c1, c2 = st.columns([1, 3])
                c1.image(vid['thumbnail'], use_container_width=True)
                
                # 제목 번역 (클릭 시 수행하여 속도 향상)
                if st.button("🇰🇷 제목 번역", key=f"tr_btn_{vid['video_id']}"):
                    trans = translate_text(vid['original_title'])
                    st.info(f"번역: {trans}")
                
                c2.markdown(f"**조회수:** {vid['views']:,}회")
                c2.link_button("▶ 영상 보기", f"https://www.youtube.com/watch?v={vid['video_id']}")
                
                # 대본 추출
                if c2.button("📜 대본 추출", key=f"ext_{vid['video_id']}"):
                    with st.spinner("추출 중..."):
                        script = get_transcript_ultimate(vid['video_id'])
                        st.session_state[f"sc_{vid['video_id']}"] = script
                
                if f"sc_{vid['video_id']}" in st.session_state:
                    s_content = st.session_state[f"sc_{vid['video_id']}"]
                    st.text_area("Script", s_content, height=200)
                    
                    if st.button("💾 히스토리 저장", key=f"sv_{vid['video_id']}"):
                        save_to_history(target_channel_name, vid['original_title'], vid['publish_date'], vid['views'], vid['video_id'], s_content)
                        st.success("저장됨")

# === [TAB 2] 히스토리 ===
with tab2:
    st.title("📂 추출된 대본 보관함")
    if st.button("새로고침", key="hist_refresh"): st.rerun()
    
    df = load_history()
    if not df.empty:
        df = df.sort_values(by='Save_Date', ascending=False)
        st.dataframe(df[['Save_Date', 'Channel', 'Title']], use_container_width=True)
        
        sel_idx = st.selectbox("기록 확인", df.index, format_func=lambda x: df.loc[x,'Title'])
        if sel_idx is not None:
            st.text_area("내용", df.loc[sel_idx, 'Transcript'], height=400)
    else:
        st.info("저장된 기록이 없습니다.")