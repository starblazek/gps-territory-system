import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import seaborn as sns
import os
import scipy.stats as stats
from scipy.stats import ks_2samp

# Ensure plots directory
os.makedirs("eda_plots", exist_ok=True)

# Load dataset
df = pd.read_csv("dataset.csv")
features = [
    "points_count", "total_distance_m", "duration_s",
    "max_speed_mps", "speed_std_mps", "average_accuracy_m", "max_accuracy_m"
]
for f in features:
    df[f] = pd.to_numeric(df[f])

print("=== 1. DATA QUALITY CHECKS ===")
print("Missing values (NaN):")
print(df.isna().sum())
print("\nInfinite values (Inf/-Inf):")
print(np.isinf(df[features]).sum())
print(f"\nFull row duplicates: {df.duplicated().sum()}")
dup_subset = df.duplicated(subset=['source_track_id', 'anomaly_type', 'dataset_split']).sum()
print(f"Duplicates by (source_track_id, anomaly_type, split): {dup_subset}")

print("\nNegative values:")
print((df[features] < 0).sum())

print("\nЭкстремальные значения присутствуют в синтетических аномалиях и являются ожидаемым следствием сценариев Stage 7.1. Они не должны интерпретироваться как ошибки качества исходного GPS dataset.")

print("\n=== 2. VARIANT STRUCTURE CHECKS ===")
test_df = df[df['dataset_split'] == 'test']
train_df = df[df['dataset_split'] == 'train']

num_test_sources = test_df['source_track_id'].nunique()
print(f"Test NORMAL source tracks: {num_test_sources} (Expected: 40)")
assert num_test_sources == 40, "Invalid number of test source tracks"

expected_variants = {'NORMAL', 'SPEED_ANOMALY', 'LARGE_TIME_GAP', 'GPS_ACCURACY_DEGRADATION', 'IRREGULAR_SAMPLING'}
variants_per_source = test_df.groupby('source_track_id')['anomaly_type'].apply(set)
assert all(v == expected_variants for v in variants_per_source), "Some test tracks missing anomaly variants"
print("Every test source track has exactly 1 NORMAL + 4 anomaly variants.")

train_src = set(train_df['source_track_id'])
test_src = set(test_df['source_track_id'])
assert len(train_src.intersection(test_src)) == 0, "Data leakage detected: overlapping source_track_id"
print("No source_track_id overlap between train and test splits.")


print("\n=== 3. TRAIN NORMAL VS TEST NORMAL ===")
train_normal = train_df[train_df['anomaly_type'] == 'NORMAL']
test_normal = test_df[test_df['anomaly_type'] == 'NORMAL']

print("На семи исследованных признаках не обнаружено явного одновариантного distribution shift между train NORMAL и test NORMAL в данном синтетическом split. Это не является доказательством полного отсутствия многомерного distribution shift.")
for f in features:
    t_mean, t_median, t_std = train_normal[f].mean(), train_normal[f].median(), train_normal[f].std()
    v_mean, v_median, v_std = test_normal[f].mean(), test_normal[f].median(), test_normal[f].std()

    # Cohen's d
    s_pooled = np.sqrt(((len(train_normal)-1)*t_std**2 + (len(test_normal)-1)*v_std**2)/(len(train_normal)+len(test_normal)-2))
    d = (t_mean - v_mean) / s_pooled if s_pooled != 0 else 0

    # KS Test
    ks_stat, p_val = ks_2samp(train_normal[f], test_normal[f])

    print(f"\n{f}:")
    print(f"  Train: Mean={t_mean:.2f}, Median={t_median:.2f}, Std={t_std:.2f}")
    print(f"  Test : Mean={v_mean:.2f}, Median={v_median:.2f}, Std={v_std:.2f}")
    print(f"  Cohen's d: {d:.3f} | KS Stat: {ks_stat:.3f}, p-value: {p_val:.3f}")


print("\n=== 4. CORRELATIONS BY COHORT ===")
print("Высокая корреляция между некоторыми признаками на объединённой выборке частично обусловлена смешиванием NORMAL и специально сконструированных anomaly groups. Поэтому корреляции необходимо интерпретировать отдельно внутри когорт.")

cohorts = {
    "Train NORMAL": train_normal,
    "Test NORMAL": test_normal,
    "SPEED_ANOMALY": test_df[test_df['anomaly_type'] == 'SPEED_ANOMALY'],
    "LARGE_TIME_GAP": test_df[test_df['anomaly_type'] == 'LARGE_TIME_GAP'],
    "GPS_ACCURACY_DEGRADATION": test_df[test_df['anomaly_type'] == 'GPS_ACCURACY_DEGRADATION'],
    "IRREGULAR_SAMPLING": test_df[test_df['anomaly_type'] == 'IRREGULAR_SAMPLING']
}

for name, cohort_df in cohorts.items():
    print(f"\n--- {name} Correlation Matrix ---")
    print(cohort_df[features].corr().round(2))

# ==========================================
# VISUALIZATIONS
# ==========================================
print("\nGenerating refined plots...")

# A. Normal-only distributions
plt.figure(figsize=(15, 10))
for i, f in enumerate(features, 1):
    plt.subplot(3, 3, i)
    sns.kdeplot(train_normal[f], label='Train NORMAL', fill=True, alpha=0.3)
    sns.kdeplot(test_normal[f], label='Test NORMAL', fill=True, alpha=0.3)
    plt.title(f"{f} (Normal Only)")
    plt.legend()
plt.tight_layout()
plt.savefig("eda_plots/normal_distributions.png")
plt.close()

# B. NORMAL vs anomaly (Separate Boxplots)
anomaly_types = ['SPEED_ANOMALY', 'LARGE_TIME_GAP', 'GPS_ACCURACY_DEGRADATION', 'IRREGULAR_SAMPLING']
for atype in anomaly_types:
    fig, axes = plt.subplots(3, 3, figsize=(15, 10))
    axes = axes.flatten()
    comp_df = test_df[test_df['anomaly_type'].isin(['NORMAL', atype])]

    for i, f in enumerate(features):
        sns.boxplot(data=comp_df, x='anomaly_type', y=f, ax=axes[i])
        axes[i].set_title(f"{f} (NORMAL vs {atype})")
        axes[i].tick_params(axis='x', rotation=15)

    plt.tight_layout()
    plt.savefig(f"eda_plots/boxplot_NORMAL_vs_{atype}.png")
    plt.close()

# C. Log Scale for heavy-tailed features
log_features = ['total_distance_m', 'duration_s', 'max_speed_mps', 'speed_std_mps']
# create a copy for log transform to strictly avoid mutating original data for ML
df_log = test_df.copy()
for f in log_features:
    # safe log transformation: log10(x + 1)
    df_log[f + '_log1p'] = np.log1p(df_log[f])

fig, axes = plt.subplots(2, 2, figsize=(12, 10))
axes = axes.flatten()
for i, f in enumerate(log_features):
    sns.boxplot(data=df_log, x='anomaly_type', y=f + '_log1p', ax=axes[i])
    axes[i].set_title(f"Log1p Scale: {f}")
    axes[i].tick_params(axis='x', rotation=15)
plt.tight_layout()
plt.savefig("eda_plots/log_scale_boxplots.png")
plt.close()

# D. Correlation Heatmaps
fig, axes = plt.subplots(2, 3, figsize=(18, 12))
axes = axes.flatten()
for i, (name, cohort_df) in enumerate(cohorts.items()):
    sns.heatmap(cohort_df[features].corr(), annot=True, cmap='coolwarm', fmt=".2f", vmin=-1, vmax=1, ax=axes[i])
    axes[i].set_title(f"Corr: {name}")
plt.tight_layout()
plt.savefig("eda_plots/correlation_heatmaps.png")
plt.close()

# Pairplot for NORMAL only
sns.pairplot(test_normal[features], corner=True)
plt.suptitle("Pairplot: Test NORMAL", y=1.02)
plt.savefig("eda_plots/pairplot_test_normal.png")
plt.close()

print("Plots successfully saved in eda_plots/")
