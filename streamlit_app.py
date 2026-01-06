
import pickle
from pathlib import Path
import pandas as pd
import numpy as np
import streamlit as st
from sklearn.linear_model import LinearRegression

st.set_page_config(page_title='Coffee Shop Forecast', layout='wide')

st.markdown(
    """
    <style>
      .app-header, .app-footer {
        background: #f3efe9;
        border: 1px solid #e2d7c8;
        border-radius: 14px;
        padding: 14px 20px;
        margin-bottom: 18px;
        color: #1e1b16;
      }
      .app-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
      }
      .app-header .title {
        font-size: 20px;
        font-weight: 700;
      }
      .app-header .meta {
        color: #6a5c4b;
        font-size: 14px;
      }
      .app-footer {
        margin-top: 28px;
        text-align: center;
        color: #6a5c4b;
        font-size: 14px;
      }
    </style>
    """,
    unsafe_allow_html=True
)

st.markdown(
    """
    <div class="app-header">
      <div class="title">Coffee Shop Insight</div>
      <div class="meta">Perkiraan penjualan berbasis data transaksi</div>
    </div>
    """,
    unsafe_allow_html=True
)

@st.cache_data
def load_daily_data(xlsx_path: str) -> pd.DataFrame:
    df = pd.read_excel(xlsx_path, sheet_name='Transactions')
    df['revenue'] = df['transaction_qty'] * df['unit_price']
    daily = (df.groupby('transaction_date', as_index=False)
               .agg(total_revenue=('revenue', 'sum'),
                    total_qty=('transaction_qty', 'sum')))
    daily = daily.sort_values('transaction_date').reset_index(drop=True)
    return daily

@st.cache_data
def load_raw_transactions(xlsx_path: str) -> pd.DataFrame:
    return pd.read_excel(xlsx_path, sheet_name='Transactions')

@st.cache_resource
def load_model(pkl_path: str):
    with open(pkl_path, 'rb') as f:
        return pickle.load(f)

def add_time_features(daily: pd.DataFrame, target_col: str) -> pd.DataFrame:
    daily = daily.copy()
    daily['day_of_week'] = daily['transaction_date'].dt.dayofweek
    daily['is_weekend'] = (daily['day_of_week'] >= 5).astype(int)
    daily['month'] = daily['transaction_date'].dt.month
    daily['lag_1'] = daily[target_col].shift(1)
    daily['lag_7'] = daily[target_col].shift(7)
    daily['roll_7'] = daily[target_col].rolling(7).mean()
    daily['roll_14'] = daily[target_col].rolling(14).mean()
    return daily

def forecast_next_days(daily_df: pd.DataFrame, model, feature_cols, target_col: str, n_days=7) -> pd.DataFrame:
    df = daily_df.copy().sort_values('transaction_date').reset_index(drop=True)

    for _ in range(n_days):
        next_date = df['transaction_date'].iloc[-1] + pd.Timedelta(days=1)
        day_of_week = next_date.dayofweek
        is_weekend = 1 if day_of_week >= 5 else 0
        month = next_date.month

        lag_1 = df[target_col].iloc[-1]
        lag_7 = df[target_col].iloc[-7] if len(df) >= 7 else df[target_col].iloc[0]
        roll_7 = df[target_col].tail(7).mean()
        roll_14 = df[target_col].tail(14).mean()

        row = pd.DataFrame([{
            'day_of_week': day_of_week,
            'is_weekend': is_weekend,
            'month': month,
            'lag_1': lag_1,
            'lag_7': lag_7,
            'roll_7': roll_7,
            'roll_14': roll_14
        }])

        pred = model.predict(row[feature_cols])[0]

        df = pd.concat([df, pd.DataFrame({
            'transaction_date': [next_date],
            target_col: [pred]
        })], ignore_index=True)

    return df.tail(n_days)[['transaction_date', target_col]]

def train_qty_model(feature_df: pd.DataFrame, feature_cols):
    model_df = feature_df.dropna().reset_index(drop=True)
    X = model_df[feature_cols]
    y = model_df['total_qty']
    model = LinearRegression()
    model.fit(X, y)
    return model, model_df

st.title('Perkiraan Penjualan Coffee Shop (Regresi Linear)')
st.write(
    'Model ini memperkirakan **total pendapatan harian** dengan fitur waktu dan riwayat. '
    'Gunakan untuk kebutuhan perkiraan jangka pendek.'
)

xlsx_path = 'Coffee_Shop.xlsx'
pkl_path = 'linear_regression_model.pkl'

if not Path(xlsx_path).exists():
    st.error('File Coffee_Shop.xlsx tidak ditemukan di folder ini.')
    st.stop()

if not Path(pkl_path).exists():
    st.error('File linear_regression_model.pkl tidak ditemukan di folder ini. Jalankan training.ipynb terlebih dahulu.')
    st.stop()

model_bundle = load_model(pkl_path)
model = model_bundle['model']
feature_cols = model_bundle['feature_cols']

def format_usd(value: float) -> str:
    if value is None or pd.isna(value):
        return '-'
    return f"${value:,.1f}"

raw_daily = load_daily_data(xlsx_path)
feature_daily_revenue = add_time_features(raw_daily, 'total_revenue')
model_daily_revenue = feature_daily_revenue.dropna().reset_index(drop=True)

feature_daily_qty = add_time_features(raw_daily, 'total_qty')
qty_model, model_daily_qty = train_qty_model(feature_daily_qty, feature_cols)

raw_tx = load_raw_transactions(xlsx_path)
raw_tx['revenue'] = raw_tx['transaction_qty'] * raw_tx['unit_price']
raw_tx['hour'] = pd.to_datetime(raw_tx['transaction_time'].astype(str), errors='coerce').dt.hour

last_date = raw_daily['transaction_date'].max().date()
min_date = last_date + pd.Timedelta(days=1)
max_date = pd.Timestamp(2027, 12, 31).date()

with st.container(border=True):
    st.subheader('Perkiraan (Pilih Tanggal)')

    with st.form('forecast_form', clear_on_submit=False):
        col_f1, col_f2 = st.columns([3, 1])
        with col_f1:
            target_date = st.date_input('Tanggal perkiraan', value=min_date, min_value=min_date, max_value=max_date)
        with col_f2:
            st.markdown('<div style="height: 28px;"></div>', unsafe_allow_html=True)
            run_forecast = st.form_submit_button('Jalankan Perkiraan')

        horizon = st.slider('Berapa hari ke depan', min_value=1, max_value=30, value=7)

    if 'forecast_result' not in st.session_state:
        st.session_state['forecast_result'] = None

    if run_forecast:
        with st.spinner('Menghitung perkiraan...'):
            days_ahead = (pd.to_datetime(target_date).date() - last_date).days
            if days_ahead <= 0:
                st.error('Tanggal prediksi harus setelah tanggal terakhir data.')
            else:
                preds = forecast_next_days(model_daily_revenue, model, feature_cols, 'total_revenue', n_days=days_ahead)
                preds = preds.rename(columns={'transaction_date': 'date', 'total_revenue': 'predicted_revenue'})
                target_pred = preds.iloc[-1]

                extended = forecast_next_days(
                    model_daily_revenue,
                    model,
                    feature_cols,
                    'total_revenue',
                    n_days=days_ahead + horizon
                )
                horizon_slice = extended.tail(horizon).rename(
                    columns={'transaction_date': 'date', 'total_revenue': 'predicted_revenue'}
                )
                horizon_slice['date'] = pd.to_datetime(horizon_slice['date']).dt.date

                st.session_state['forecast_result'] = {
                    'target_pred': target_pred,
                    'horizon_slice': horizon_slice
                }

    if st.session_state['forecast_result'] is not None:
        target_pred = st.session_state['forecast_result']['target_pred']
        horizon_slice = st.session_state['forecast_result']['horizon_slice']

        st.metric('Perkiraan Pendapatan di Tanggal Terpilih', format_usd(target_pred['predicted_revenue']))
        st.write(f"Tanggal: {target_pred['date'].date()}")

        col_t1, col_t2 = st.columns(2)
        with col_t1:
            horizon_table = horizon_slice.copy()
            horizon_table['predicted_revenue'] = horizon_table['predicted_revenue'].apply(format_usd)
            horizon_table = horizon_table.rename(columns={'predicted_revenue': 'perkiraan_pendapatan'})
            st.dataframe(horizon_table, use_container_width=True)
        with col_t2:
            chart_df = horizon_slice.copy()
            chart_df['date'] = pd.to_datetime(chart_df['date'])
            st.line_chart(chart_df, x='date', y='predicted_revenue')

with st.container(border=True):
    st.subheader('Jam Penjualan Tertinggi')
    hour_options = sorted(raw_tx['hour'].dropna().unique().astype(int).tolist())
    selected_hour = st.selectbox(
        'Pilih jam',
        hour_options,
        format_func=lambda h: f"{h:02d}:00"
    )

    drink_categories = ['Coffee', 'Tea', 'Drinking Chocolate']
    tx_hour = raw_tx[
        (raw_tx['hour'] == selected_hour) &
        (raw_tx['product_category'].isin(drink_categories))
    ]

    if tx_hour.empty:
        st.info('Tidak ada data minuman pada jam tersebut.')
    else:
        top3 = (tx_hour.groupby('product_detail', as_index=False)
                .agg(total_revenue=('revenue', 'sum'),
                    total_qty=('transaction_qty', 'sum'))
                .sort_values('total_revenue', ascending=False)
                .head(3))

        top3 = top3.rename(columns={
            'product_detail': 'nama_minuman',
            'total_revenue': 'total_pendapatan',
            'total_qty': 'total_jumlah'
        })
        top3['total_pendapatan'] = top3['total_pendapatan'].apply(format_usd)

        st.write('3 minuman terlaris (berdasarkan pendapatan) pada jam terpilih:')
        st.dataframe(top3, use_container_width=True)

with st.container(border=True):
    st.subheader('Saran Pengisian Ulang Stok (Pilih Tanggal)')
    restock_start = st.date_input('Tanggal mulai isi ulang', value=min_date, min_value=min_date, max_value=max_date)
    restock_end = st.date_input('Tanggal akhir isi ulang', value=min_date + pd.Timedelta(days=6), min_value=min_date, max_value=max_date)
    safety_pct = st.slider('Stok pengaman (%)', min_value=0, max_value=50, value=10)

    start_days = (pd.to_datetime(restock_start).date() - last_date).days
    end_days = (pd.to_datetime(restock_end).date() - last_date).days

    if start_days <= 0 or end_days <= 0 or end_days < start_days:
        st.error('Tanggal pengisian ulang tidak valid. Pastikan rentang setelah tanggal terakhir data.')
    else:
        qty_forecast = forecast_next_days(model_daily_qty, qty_model, feature_cols, 'total_qty', n_days=end_days)
        qty_window = qty_forecast.tail(end_days - start_days + 1)
        qty_sum = qty_window['total_qty'].sum()
        restock_recommendation = int(np.ceil(qty_sum * (1 + (safety_pct / 100))))

        st.write(f"Perkiraan total jumlah ({restock_start} s/d {restock_end}): **{qty_sum:.0f}** item")
        st.write(f"Saran isi ulang (dengan stok pengaman {safety_pct}%): **{restock_recommendation}** item")

st.subheader('Data Harian (Preview)')
st.dataframe(raw_daily.head(10), use_container_width=True)

st.markdown(
    """
    <div class="app-footer">
      Coffee Shop Insight &mdash; versi Streamlit
    </div>
    """,
    unsafe_allow_html=True
)
