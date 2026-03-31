import streamlit as st
import requests
import pandas as pd

# --- ページ設定 ---
st.set_page_config(page_title="J-Quants 財務情報リスト (V2)", layout="wide")
st.title("📊 J-Quants 財務情報リスト (PL / CF)")
st.markdown("指定した銘柄の**通期（FY）**の財務情報から、**PL・CF（時系列）**を百万円単位で表示します。")

# --- 辞書定義（英語のAPI項目名を日本語に変換） ---
COLUMN_MAP = {
    "CurFYEn": "決算期",
    "Sales": "売上高",
    "OP": "営業利益",
    "OdP": "経常利益",
    "NP": "当期純利益",
    "CFO": "営業CF",
    "CFI": "投資CF",
    "CFF": "財務CF",
}

# --- サイドバー (設定・認証) ---
st.sidebar.header("🔑 認証設定")
api_key = st.sidebar.text_input("API Key", type="password", help="J-Quantsダッシュボードで取得したAPI Keyを入力してください。")
st.sidebar.markdown("[J-Quants ダッシュボード](https://jquants.com/dashboard) からAPI Keyを取得できます。")

# --- 関数定義 ---
@st.cache_data(ttl=3600, show_spinner=False)
def fetch_company_info(api_key, code):
    """【新規】J-Quants API V2から銘柄情報を取得して企業名を返す"""
    url = "https://api.jquants.com/v2/listed/info"
    headers = {"x-api-key": api_key}
    params = {"code": code}
    try:
        response = requests.get(url, headers=headers, params=params)
        if response.status_code == 200:
            info_list = response.json().get("info", [])
            if info_list:
                return info_list[0].get("CompanyName", "不明な企業名")
    except:
        pass
    return "不明な企業名"

@st.cache_data(ttl=3600, show_spinner=False)
def fetch_financial_summary(api_key, code):
    """J-Quants API V2から財務情報(サマリ)を取得する"""
    url = "https://api.jquants.com/v2/fins/summary"
    headers = {"x-api-key": api_key}
    params = {"code": code}
    response = requests.get(url, headers=headers, params=params)
    if response.status_code == 200:
        return pd.DataFrame(response.json().get("data", []))
    else:
        try:
            error_msg = response.json().get("message", "不明なエラー")
        except:
            error_msg = response.text
        raise ValueError(f"サマリ取得エラー: {response.status_code} / {error_msg}")

def format_million(x):
    """数値を百万円単位のカンマ区切り文字列に変換"""
    if pd.isna(x) or x == "" or x is None:
        return "-"
    try:
        return f"{int(float(x) / 1000000):,.0f}"
    except:
        return "-"

# --- メイン画面 ---
if not api_key:
    st.warning("👈 まずは左側のサイドバーに API Key を入力してください。")
else:
    st.sidebar.success("✅ API Key 入力済み")
    
    # 検索設定エリア
    st.subheader("🔍 検索条件の設定")
    target_code = st.text_input("銘柄コード (4桁 または 5桁)", max_chars=5, placeholder="例: 2924")
    
    fetch_button = st.button("データを取得して表示する", type="primary")

    st.markdown("---")

    # ボタンが押された時の処理
    if fetch_button:
        if not target_code:
            st.error("銘柄コードを入力してください。")
        else:
            with st.spinner("J-Quants APIからデータを取得・処理中..."):
                try:
                    search_code = target_code if len(target_code) == 5 else target_code + "0"
                    
                    # 企業名の取得
                    company_name = fetch_company_info(api_key, search_code)
                    
                    # データの取得
                    df_raw = fetch_financial_summary(api_key, search_code)
                    
                    if not df_raw.empty:
                        # --- PL・CF用 (summaryデータ) の処理 ---
                        if "CurPerType" in df_raw.columns:
                            df_raw = df_raw[df_raw["CurPerType"] == "FY"]
                        elif "DocType" in df_raw.columns:
                            df_raw = df_raw[df_raw["DocType"].str.contains("FY", na=False)]
                            
                        if "DocType" in df_raw.columns:
                            df_raw = df_raw[~df_raw["DocType"].str.contains("EarnForecastRevision", na=False)]
                            df_raw = df_raw[~df_raw["DocType"].str.contains("DivForecastRevision", na=False)]
                            
                        if "DisclosedDate" in df_raw.columns:
                            df_raw = df_raw.sort_values("DisclosedDate", ascending=False)
                            
                        if "CurFYEn" in df_raw.columns:
                            df_raw = df_raw.drop_duplicates(subset=["CurFYEn"], keep="first")
                            
                        if len(df_raw) == 0:
                            st.warning("通期（FY）のデータが見つかりませんでした。")
                            st.session_state['data_found'] = False
                        else:
                            df_display = df_raw.copy()
                            df_display = df_display.rename(columns=COLUMN_MAP)
                                
                            if "決算期" in df_display.columns:
                                def format_fy(date_str):
                                    if pd.isna(date_str) or not isinstance(date_str, str): return "-"
                                    try:
                                        parts = date_str.split("-")
                                        if len(parts) >= 2:
                                            return f"{parts[0]}年{int(parts[1])}月期"
                                    except:
                                        pass
                                    return date_str
                                df_display["決算期"] = df_display["決算期"].apply(format_fy)
                            else:
                                df_display["決算期"] = "不明"

                            for col in ["売上高", "営業利益", "経常利益", "当期純利益", "営業CF", "投資CF", "財務CF"]:
                                if col not in df_display.columns:
                                    df_display[col] = "-"
                            
                            # 【PL用データフレームの作成・転置】
                            pl_cols = ["決算期", "売上高", "営業利益", "経常利益", "当期純利益"]
                            df_pl = df_display[pl_cols].copy()
                            for col in ["売上高", "営業利益", "経常利益", "当期純利益"]:
                                df_pl[col] = df_pl[col].apply(format_million)
                            df_pl = df_pl.set_index("決算期").T
                            
                            # 【CF用データフレームの作成・転置】
                            cf_cols = ["決算期", "営業CF", "投資CF", "財務CF"]
                            df_cf = df_display[cf_cols].copy()
                            for col in ["営業CF", "投資CF", "財務CF"]:
                                df_cf[col] = df_cf[col].apply(format_million)
                            df_cf = df_cf.set_index("決算期").T

                            # データを「セッションステート」に保存
                            st.session_state['df_pl'] = df_pl
                            st.session_state['df_cf'] = df_cf
                            st.session_state['search_code'] = search_code
                            st.session_state['company_name'] = company_name
                            st.session_state['data_found'] = True
                        
                    else:
                        st.session_state['data_found'] = False
                        st.session_state['search_code'] = search_code
                        st.session_state['company_name'] = company_name
                        
                except ValueError as e:
                    st.error("❌ データの取得に失敗しました。API Keyが正しいか確認してください。")
                    st.info(f"詳細: {e}")
                    if 'data_found' in st.session_state:
                        del st.session_state['data_found']

    # 保存されたデータがあれば常に表示する処理
    if st.session_state.get('data_found') is True:
        search_code = st.session_state['search_code']
        company_name = st.session_state['company_name']
        df_pl = st.session_state['df_pl']
        df_cf = st.session_state['df_cf']
        
        st.success(f"銘柄コード [{search_code}] {company_name} のデータを取得しました！ (単位: 百万円)")
        
        # --- PLデータの表示 ---
        st.subheader("📉 PL（損益計算書）")
        df_pl.index.name = None
        st.dataframe(df_pl, use_container_width=True)
        
        # --- CFデータの表示 ---
        st.subheader("💸 CF（キャッシュフロー計算書）")
        df_cf.index.name = None
        st.dataframe(df_cf, use_container_width=True)
        
        # --- CSVダウンロード処理 ---
        csv_text = f"企業名: {company_name} ({search_code})\n\n"
        csv_text += "【PL（損益計算書）】\n"
        csv_text += df_pl.to_csv() + "\n"
        
        csv_text += "【CF（キャッシュフロー計算書）】\n"
        csv_text += df_cf.to_csv() + "\n"
            
        csv_bytes = csv_text.encode('utf-8-sig')
        
        st.download_button(
            label="📥 PLとCFをまとめてCSVでダウンロード",
            data=csv_bytes,
            file_name=f"{search_code}_PL_CF_list.csv",
            mime="text/csv"
        )
    elif st.session_state.get('data_found') is False:
        search_code = st.session_state.get('search_code')
        company_name = st.session_state.get('company_name', '不明')
        st.info(f"銘柄コード [{search_code}] {company_name} の財務データは見つかりませんでした。")