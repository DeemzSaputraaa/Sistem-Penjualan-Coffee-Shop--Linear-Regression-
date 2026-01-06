import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BASE_DIR.parent
DATA_PATH = ROOT_DIR / 'Coffee_Shop.xlsx'
MODEL_PATH = ROOT_DIR / 'linear_regression_model.pkl'

DRINK_CATEGORIES = {'Coffee', 'Tea', 'Drinking Chocolate'}


def load_data():
    df = pd.read_excel(DATA_PATH, sheet_name='Transactions')
    df['revenue'] = df['transaction_qty'] * df['unit_price']
    df['hour'] = pd.to_datetime(df['transaction_time'].astype(str), errors='coerce').dt.hour
    daily = (
        df.groupby('transaction_date', as_index=False)
        .agg(total_revenue=('revenue', 'sum'),
            total_qty=('transaction_qty', 'sum'))
        .sort_values('transaction_date')
        .reset_index(drop=True)
    )
    return df, daily


def load_model():
    with open(MODEL_PATH, 'rb') as f:
        return json.load(f) if False else None


def load_model_bundle():
    import pickle
    with open(MODEL_PATH, 'rb') as f:
        return pickle.load(f)


def add_time_features(daily, target_col):
    daily = daily.copy()
    daily['day_of_week'] = daily['transaction_date'].dt.dayofweek
    daily['is_weekend'] = (daily['day_of_week'] >= 5).astype(int)
    daily['month'] = daily['transaction_date'].dt.month
    daily['lag_1'] = daily[target_col].shift(1)
    daily['lag_7'] = daily[target_col].shift(7)
    daily['roll_7'] = daily[target_col].rolling(7).mean()
    daily['roll_14'] = daily[target_col].rolling(14).mean()
    return daily


def forecast_next_days(daily_df, model, feature_cols, target_col, n_days=7):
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


def train_qty_model(daily, feature_cols):
    feature_daily_qty = add_time_features(daily, 'total_qty')
    model_df = feature_daily_qty.dropna().reset_index(drop=True)
    X = model_df[feature_cols]
    y = model_df['total_qty']
    model = LinearRegression()
    model.fit(X, y)
    return model, model_df


def handle_meta(raw_df, daily):
    first_date = daily['transaction_date'].min().date()
    last_date = daily['transaction_date'].max().date()
    min_date = (last_date + pd.Timedelta(days=1)).date()
    max_date = (last_date + pd.Timedelta(days=730)).date()
    hours = sorted(raw_df['hour'].dropna().astype(int).unique().tolist())
    return {
        'date_start': str(first_date),
        'date_end': str(last_date),
        'last_date': str(last_date),
        'min_date': str(min_date),
        'max_date': str(max_date),
        'total_days': int(len(daily)),
        'hours': hours
    }


def handle_forecast(daily, model, feature_cols, target_date, horizon):
    last_date = daily['transaction_date'].max().date()
    target_date = pd.to_datetime(target_date).date()
    days_ahead = (target_date - last_date).days
    if days_ahead <= 0:
        return {'error': 'Tanggal prediksi harus setelah tanggal terakhir data.'}

    feature_daily = add_time_features(daily, 'total_revenue')
    model_daily = feature_daily.dropna().reset_index(drop=True)

    preds = forecast_next_days(model_daily, model, feature_cols, 'total_revenue', n_days=days_ahead)
    target_pred = preds.iloc[-1]

    extended = forecast_next_days(model_daily, model, feature_cols, 'total_revenue', n_days=days_ahead + int(horizon))
    horizon_slice = extended.tail(int(horizon)).copy()

    target = {
        'date': str(pd.to_datetime(target_pred['transaction_date']).date()),
        'predicted_revenue': float(target_pred['total_revenue'])
    }

    horizon_list = [
        {
            'date': str(pd.to_datetime(row['transaction_date']).date()),
            'predicted_revenue': float(row['total_revenue'])
        }
        for _, row in horizon_slice.iterrows()
    ]

    return {'target': target, 'horizon': horizon_list}


def handle_top3(raw_df, hour):
    hour = int(hour)
    tx_hour = raw_df[
        (raw_df['hour'] == hour) &
        (raw_df['product_category'].isin(DRINK_CATEGORIES))
    ]
    if tx_hour.empty:
        return {'top3': []}

    top3 = (
        tx_hour.groupby('product_detail', as_index=False)
        .agg(total_revenue=('revenue', 'sum'),
             total_qty=('transaction_qty', 'sum'))
        .sort_values('total_revenue', ascending=False)
        .head(3)
    )

    return {
        'top3': [
            {
                'nama_minuman': row['product_detail'],
                'total_pendapatan': float(row['total_revenue']),
                'total_jumlah': int(row['total_qty'])
            }
            for _, row in top3.iterrows()
        ]
    }


def handle_restock(daily, model, feature_cols, start_date, end_date, safety_pct):
    last_date = daily['transaction_date'].max().date()
    start_date = pd.to_datetime(start_date).date()
    end_date = pd.to_datetime(end_date).date()

    start_days = (start_date - last_date).days
    end_days = (end_date - last_date).days
    if start_days <= 0 or end_days <= 0 or end_days < start_days:
        return {'error': 'Tanggal pengisian ulang tidak valid. Pastikan rentang setelah tanggal terakhir data.'}

    qty_model, model_daily_qty = train_qty_model(daily, feature_cols)
    qty_forecast = forecast_next_days(model_daily_qty, qty_model, feature_cols, 'total_qty', n_days=end_days)
    qty_window = qty_forecast.tail(end_days - start_days + 1)

    qty_sum = float(qty_window['total_qty'].sum())
    restock_recommendation = int(np.ceil(qty_sum * (1 + (float(safety_pct) / 100))))

    return {
        'qty_sum': qty_sum,
        'restock_recommendation': restock_recommendation
    }


def main():
    try:
        payload = json.loads(sys.stdin.read() or '{}')
    except json.JSONDecodeError:
        payload = {}

    action = payload.get('action')

    if not DATA_PATH.exists() or not MODEL_PATH.exists():
        print(json.dumps({'error': 'Data atau model tidak ditemukan.'}))
        return

    raw_df, daily = load_data()
    model_bundle = load_model_bundle()
    model = model_bundle['model']
    feature_cols = model_bundle['feature_cols']

    if action == 'meta':
        result = handle_meta(raw_df, daily)
    elif action == 'forecast':
        result = handle_forecast(daily, model, feature_cols, payload.get('target_date'), payload.get('horizon', 7))
    elif action == 'top3':
        result = handle_top3(raw_df, payload.get('hour'))
    elif action == 'restock':
        result = handle_restock(daily, model, feature_cols, payload.get('start_date'), payload.get('end_date'), payload.get('safety_pct', 0))
    else:
        result = {'error': 'Action tidak dikenali.'}

    print(json.dumps(result))


if __name__ == '__main__':
    main()
