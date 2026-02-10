import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px

# 設定網頁標題與寬度
st.set_page_config(page_title="PQC 數據分析系統", layout="wide")
st.title("📊 PQC 檢測數據綜合趨勢分析")

# 定義顯示名稱與原始名稱(I 欄)的對照表
NAME_MAPPING = {
    "1C1A_尺寸安定性-(MD)": "1C1A_尺寸安定性-Method B(MD)",
    "1C1B_尺寸安定性-(TD)": "1C1B_尺寸安定性-Method B(TD)",
    "1C2A_尺寸安定性-(MD)": "1C2A_尺寸安定性-Method C(MD)",
    "1C2B_尺寸安定性-(TD)": "1C2B_尺寸安定性-Method C(TD)",
    "1D10_蝕刻前總厚(um)": "1D10_蝕刻前總厚(um)"
}
REVERSE_MAPPING = {v: k for k, v in NAME_MAPPING.items()}

@st.cache_data
def load_data(file):
    return pd.read_excel(file, sheet_name=None)

# --- 側邊欄 ---
st.sidebar.header("📁 資料來源")
uploaded_file = st.sidebar.file_uploader("請上傳 PQC Excel 檔案 (.xlsx)", type=["xlsx"])

if uploaded_file:
    try:
        sheets_dict = load_data(uploaded_file)
        sheet_names = list(sheets_dict.keys())
        selected_sheet = st.sidebar.selectbox("1. 選擇工作表 (Sheet)", sheet_names)
        
        df = sheets_dict[selected_sheet].copy()
        
        # 欄位檢查
        if '檢驗名稱' not in df.columns or '檢驗日期' not in df.columns:
            st.error("Excel 格式不符：找不到 '檢驗名稱' (I 欄) 或 '檢驗日期' 欄位。")
            st.stop()
            
        # 強制轉換數值欄位，避免字串比對錯誤
        num_cols = ['量測值一', '量測值二', '量測值三', '量測值四', '量測值五', '檢驗下限', '檢驗上限']
        for col in num_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')

        # 日期與月份處理
        df['檢驗日期'] = pd.to_datetime(df['檢驗日期'])
        df['月份'] = df['檢驗日期'].dt.strftime('%Y/%m')

        st.sidebar.markdown("---")
        st.sidebar.header("🔍 篩選條件")

        # 1. 產品篩選
        prods = sorted(df['Product Name'].unique().astype(str))
        target_prod = '2KPDR1003JCJ'
        sel_prod = st.sidebar.selectbox("2. 選擇產品名稱", prods, index=prods.index(target_prod) if target_prod in prods else 0)
        df_p = df[df['Product Name'] == sel_prod].copy()

        # 2. 月份篩選
        available_months = sorted(df_p['月份'].dropna().unique(), reverse=True)
        sel_months = st.sidebar.multiselect("3. 選擇月份 (yyyy/mm)", available_months, default=available_months)
        df_m = df_p[df_p['月份'].isin(sel_months)]

        # 3. 檢驗項目篩選
        actual_names_in_data = df_m['檢驗名稱'].unique()
        display_options = [k for k, v in NAME_MAPPING.items() if v in actual_names_in_data]
        
        if not display_options:
            st.warning("所選月份中找不到指定的檢驗項目。")
            st.stop()

        sel_display_names = st.sidebar.multiselect("4. 選擇要查看的項目", display_options, default=display_options)
        sel_original_names = [NAME_MAPPING[name] for name in sel_display_names]

        # 4. 料號篩選 (取代原有的母批篩選)
        df_target = df_m[df_m['檢驗名稱'].isin(sel_original_names)]
        parts = sorted(df_target['料號'].unique().astype(str))
        sel_parts = st.sidebar.multiselect("5. 選擇料號 (F 欄)", parts, default=parts)

        # --- 數據核心處理 ---
        # 1. 先依據選定的料號進行過濾
        plot_df = df_target[df_target['料號'].isin(sel_parts)].copy()
        
        # 2. 針對「檢驗項目」+「母批」取檢驗日期的最後一版 (核心需求)
        if not plot_df.empty:
            plot_df = plot_df.sort_values('檢驗日期').drop_duplicates(subset=['檢驗名稱', '母批'], keep='last').sort_values('檢驗日期')

        if plot_df.empty:
            st.info("💡 請在左側調整篩選條件（月份、料號等）。")
        else:
            st.subheader(f"📈 綜合趨勢分析：{sel_prod}")
            
            fig = go.Figure()
            color_palette = px.colors.qualitative.Dark24
            c_idx = 0
            
            for original_name in sel_original_names:
                item_data = plot_df[plot_df['檢驗名稱'] == original_name]
                if item_data.empty: continue
                
                disp_label = REVERSE_MAPPING.get(original_name, original_name)
                is_stability = any(code in disp_label for code in ["1C1A", "1C1B", "1C2A", "1C2B"])
                meas_cols = ['量測值一', '量測值二'] if is_stability else ['量測值一', '量測值二', '量測值三', '量測值四', '量測值五']
                
                legend_prefix = disp_label.split('_')[-1]

                for col in meas_cols:
                    if col in item_data.columns and item_data[col].notnull().any():
                        fig.add_trace(go.Scatter(
                            x=item_data['檢驗日期'],
                            y=item_data[col],
                            mode='lines+markers',
                            name=f"{legend_prefix} - {col}",
                            text=item_data['母批'], # 點位標記仍顯示母批以便追溯
                            line=dict(color=color_palette[c_idx % len(color_palette)]),
                            hovertemplate=f"項目: {disp_label}<br>母批: %{{text}}<br>時間: %{{x|%Y/%m/%d %H:%M}}<br>數值: %{{y}}"
                        ))
                        c_idx += 1

            # 加入規格線 (基準為當前選中數據的最新一筆規格)
            last_row = plot_df.iloc[-1]
            lsl, usl = last_row['檢驗下限'], last_row['檢驗上限']
            if pd.notnull(lsl): fig.add_hline(y=lsl, line_dash="dash", line_color="red", opacity=0.5, annotation_text=f"LSL:{lsl}")
            if pd.notnull(usl): fig.add_hline(y=usl, line_dash="dash", line_color="red", opacity=0.5, annotation_text=f"USL:{usl}")

            fig.update_layout(
                height=700, xaxis_title="檢驗日期", yaxis_title="量測值",
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
                hovermode="closest"
            )
            fig.update_xaxes(tickformat="%Y/%m")
            st.plotly_chart(fig, use_container_width=True)

            # --- 異常清單 (OOS) ---
            st.subheader("⚠️ 規格超限檢查")
            oos_records = []
            for _, row in plot_df.iterrows():
                orig_name = row['檢驗名稱']
                disp_name = REVERSE_MAPPING.get(orig_name, orig_name)
                is_stability = any(code in disp_name for code in ["1C1A", "1C1B", "1C2A", "1C2B"])
                check_cols = ['量測值一', '量測值二'] if is_stability else ['量測值一', '量測值二', '量測值三', '量測值四', '量測值五']
                
                cur_lsl, cur_usl = row['檢驗下限'], row['檢驗上限']
                for c in check_cols:
                    v = row[c]
                    try:
                        if pd.notnull(v):
                            if pd.notnull(cur_lsl) and float(v) < float(cur_lsl):
                                oos_records.append({"項目": disp_name, "料號": row['料號'], "母批": row['母批'], "日期": row['檢驗日期'].strftime('%Y/%m/%d %H:%M'), "欄位": c, "數值": v, "限制": f"LSL:{cur_lsl}"})
                            if pd.notnull(cur_usl) and float(v) > float(cur_usl):
                                oos_records.append({"項目": disp_name, "料號": row['料號'], "母批": row['母批'], "日期": row['檢驗日期'].strftime('%Y/%m/%d %H:%M'), "欄位": c, "數值": v, "限制": f"USL:{cur_usl}"})
                    except:
                        continue
            
            if oos_records:
                st.error("偵測到超出規格數據！")
                st.table(pd.DataFrame(oos_records))
            else:
                st.success("✅ 選中條件下之數據皆符合規格。")

            with st.expander("查看原始數據細節"):
                temp_display = plot_df.copy()
                temp_display['檢驗日期'] = temp_display['檢驗日期'].dt.strftime('%Y/%m/%d %H:%M')
                st.dataframe(temp_display)

    except Exception as e:
        st.error(f"分析失敗：{e}")
else:
    st.info("⬅️ 請先上傳 Excel 檔案以進行分析。")