import pandas as pd
import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import IsolationForest
from sklearn.metrics import confusion_matrix, precision_score, recall_score, f1_score, roc_auc_score, average_precision_score, roc_curve, precision_recall_curve
import matplotlib.pyplot as plt
import seaborn as sns
import os

os.makedirs("ml_results", exist_ok=True)

# 1. Load Data
df = pd.read_csv("dataset.csv")

features = [
    "points_count", "total_distance_m", "duration_s",
    "max_speed_mps", "speed_std_mps", "average_accuracy_m", "max_accuracy_m"
]
for f in features:
    df[f] = pd.to_numeric(df[f])

# Ground truth: ANOMALY=1, NORMAL=0
df["y_true"] = (df["anomaly_type"] != "NORMAL").astype(int)

# Split dataset
train_df = df[df["dataset_split"] == "train"].copy()
test_df = df[df["dataset_split"] == "test"].copy()

print("Train shape:", train_df.shape)
print("Test shape:", test_df.shape)

X_train = train_df[features].values
X_test = test_df[features].values
y_test = test_df["y_true"].values

# 2. Preprocessing
scaler = StandardScaler()
X_train_scaled = scaler.fit_transform(X_train)
X_test_scaled = scaler.transform(X_test)

# 3. Isolation Forest Base Model
iso_f = IsolationForest(n_estimators=300, contamination="auto", random_state=42, n_jobs=-1)
iso_f.fit(X_train_scaled)

# 4. Threshold Selection on TRAIN NORMAL
# In sklearn IF, decision_function returns > 0 for normal, < 0 for anomalies.
# We reverse the sign so higher score = more anomalous.
train_scores = -iso_f.decision_function(X_train_scaled)

# Let's pick the 95th percentile of anomaly scores on train NORMAL as our threshold
# (which gives a 5% FPR on train data by design)
threshold = np.percentile(train_scores, 95)
print(f"Calculated Threshold (95th percentile of Train NORMAL): {threshold:.4f}")
train_fp = (train_scores > threshold).sum()
train_total = len(train_scores)
train_fpr = train_fp / train_total
print(f"Train False Positives: {train_fp}")
print(f"Train Total: {train_total}")
print(f"Train FPR: {train_fpr:.4f}")

# 5. Evaluation on TEST
test_scores = -iso_f.decision_function(X_test_scaled)
test_preds = (test_scores > threshold).astype(int)

test_df["anomaly_score"] = test_scores
test_df["prediction"] = test_preds

def evaluate(y_true, y_pred, scores):
    prec = precision_score(y_true, y_pred, zero_division=0)
    rec = recall_score(y_true, y_pred, zero_division=0)
    f1 = f1_score(y_true, y_pred, zero_division=0)
    roc_auc = roc_auc_score(y_true, scores)
    pr_auc = average_precision_score(y_true, scores)
    return prec, rec, f1, roc_auc, pr_auc

prec, rec, f1, roc_auc, pr_auc = evaluate(y_test, test_preds, test_scores)
print("\n--- OVERALL METRICS ---")
print(f"Precision: {prec:.4f}")
print(f"Recall:    {rec:.4f}")
print(f"F1 Score:  {f1:.4f}")
print(f"ROC-AUC:   {roc_auc:.4f}")
print(f"PR-AUC:    {pr_auc:.4f}")

# Confusion matrix
cm = confusion_matrix(y_test, test_preds)
print("\nConfusion Matrix:")
print(cm)

plt.figure(figsize=(6, 5))
sns.heatmap(cm, annot=True, fmt='d', cmap='Blues', xticklabels=['Predicted NORMAL', 'Predicted ANOMALY'], yticklabels=['Actual NORMAL', 'Actual ANOMALY'])
plt.title("Confusion Matrix (Isolation Forest)")
plt.tight_layout()
plt.savefig("ml_results/confusion_matrix.png")
plt.close()

# 6. Per-type Evaluation
anomaly_types = ["SPEED_ANOMALY", "LARGE_TIME_GAP", "GPS_ACCURACY_DEGRADATION", "IRREGULAR_SAMPLING"]
print("\n--- PER-TYPE RECALL ---")
for atype in anomaly_types:
    subset = test_df[test_df["anomaly_type"] == atype]
    detected = subset["prediction"].sum()
    total = len(subset)
    recall = detected / total if total > 0 else 0
    print(f"{atype:<25} | Detected / Total: {detected}/{total} | Recall: {recall:.4f}")

# 7. Rule-based Baseline (max_speed_mps > 15)
print("\n--- RULE-BASED BASELINE (max_speed_mps > 15) ---")
test_df["baseline_pred"] = (test_df["max_speed_mps"] > 15.0).astype(int)

# since baseline rule doesn't give a continuous score, ROC/PR AUC isn't strictly defined cleanly without it,
# but we can just compute point precision/recall
base_prec = precision_score(y_test, test_df["baseline_pred"], zero_division=0)
base_rec = recall_score(y_test, test_df["baseline_pred"], zero_division=0)
base_f1 = f1_score(y_test, test_df["baseline_pred"], zero_division=0)

print(f"Precision: {base_prec:.4f}")
print(f"Recall:    {base_rec:.4f}")
print(f"F1 Score:  {base_f1:.4f}")

print("\nBaseline Per-Type Recall:")
for atype in anomaly_types:
    subset = test_df[test_df["anomaly_type"] == atype]
    detected = subset["baseline_pred"].sum()
    total = len(subset)
    recall = detected / total if total > 0 else 0
    print(f"{atype:<25} | Detected / Total: {detected}/{total} | Recall: {recall:.4f}")

# 8. Score Distributions
plt.figure(figsize=(10, 6))
sns.histplot(data=test_df, x="anomaly_score", hue="anomaly_type", kde=True, bins=40, common_norm=False)
plt.axvline(threshold, color='red', linestyle='--', label=f'Threshold ({threshold:.2f})')
plt.title("Anomaly Score Distribution by Anomaly Type")
plt.legend()
plt.tight_layout()
plt.savefig("ml_results/score_distribution.png")
plt.close()

# ROC and PR curves
fpr, tpr, _ = roc_curve(y_test, test_scores)
pr_precision, pr_recall, _ = precision_recall_curve(y_test, test_scores)

fig, axes = plt.subplots(1, 2, figsize=(12, 5))
axes[0].plot(fpr, tpr, label=f"ROC Curve (AUC={roc_auc:.3f})")
axes[0].plot([0,1], [0,1], 'k--')
axes[0].set_title("ROC Curve")
axes[0].set_xlabel("FPR")
axes[0].set_ylabel("TPR")
axes[0].legend()

axes[1].plot(pr_recall, pr_precision, label=f"PR Curve (AUC={pr_auc:.3f})")
axes[1].set_title("Precision-Recall Curve")
axes[1].set_xlabel("Recall")
axes[1].set_ylabel("Precision")
axes[1].legend()

plt.tight_layout()
plt.savefig("ml_results/roc_pr_curves.png")
plt.close()


# 9. Sensitivity Analysis
print("\n--- SENSITIVITY ANALYSIS ---")
def run_sensitivity(drop_feature):
    subset_features = [f for f in features if f != drop_feature]
    X_train_sub = train_df[subset_features].values
    X_test_sub = test_df[subset_features].values

    scaler_sub = StandardScaler()
    X_train_sub_sc = scaler_sub.fit_transform(X_train_sub)
    X_test_sub_sc = scaler_sub.transform(X_test_sub)

    model = IsolationForest(n_estimators=300, contamination="auto", random_state=42, n_jobs=-1)
    model.fit(X_train_sub_sc)

    train_sc = -model.decision_function(X_train_sub_sc)
    thresh = np.percentile(train_sc, 95)

    test_sc = -model.decision_function(X_test_sub_sc)
    preds = (test_sc > thresh).astype(int)

    rec = recall_score(y_test, preds, zero_division=0)
    roc = roc_auc_score(y_test, test_sc)
    print(f"Dropped '{drop_feature}': Recall={rec:.4f}, ROC-AUC={roc:.4f}")

    # Per type
    sub_test_df = test_df.copy()
    sub_test_df["pred"] = preds
    for atype in anomaly_types:
        ss = sub_test_df[sub_test_df["anomaly_type"] == atype]
        d = ss["pred"].sum()
        t = len(ss)
        print(f"   {atype:<25}: Recall {d/t:.4f}")

run_sensitivity("average_accuracy_m")
run_sensitivity("max_accuracy_m")
run_sensitivity("max_speed_mps")
