# ML Report: Stage 7.3 (Isolation Forest Anomaly Detection)

## 1. Dataset & Экспериментальная постановка
- **Обучающая выборка (TRAIN)**: 160 NORMAL треков.
- **Тестовая выборка (TEST)**: 40 NORMAL + 160 ANOMALY треков (по 40 каждого из 4 типов).
- **Признаки (Features)**: 7 базовых ML-признаков (`points_count`, `total_distance_m`, `duration_s`, `max_speed_mps`, `speed_std_mps`, `average_accuracy_m`, `max_accuracy_m`). Никакие ID, типы или метки сплитов не использовались при обучении.

## 2. Preprocessing, Обучение & Threshold
- **Scaler**: `StandardScaler`. Обучен (`fit`) строго на `TRAIN NORMAL`. Тестовые данные только трансформированы.
- **Модель**: `IsolationForest(n_estimators=300, contamination="auto", random_state=42, n_jobs=-1)`. Обучена только на `TRAIN NORMAL`.
- **Threshold Methodology**:
  Threshold определяется как 95-й перцентиль anomaly scores `TRAIN NORMAL`. Фактический FPR на конечной обучающей выборке рассчитывается отдельно:
  - `train_false_positives`: 8
  - `train_total`: 160
  - `train_fpr`: 0.0500 (ровно 5.0%)

  Тестовые метки нигде не использовались при выборе порога или обучении скейлера.

## 3. Overall Metrics (Test Set)
| Metric | Isolation Forest | Rule Baseline (`max_speed > 15`) |
|--------|-----------------|----------------------------------|
| **Precision** | 0.9811 | 1.0000 |
| **Recall** | 0.3250 | 0.5000 |
| **F1 Score** | 0.4883 | 0.6667 |
| **ROC-AUC** | 0.9189 | N/A |
| **PR-AUC** | 0.9667 | N/A |

> ROC-AUC/PR-AUC рассчитаны с использованием непрерывного anomaly score (инвертированного decision_function, где более высокие значения = большая аномальность) относительно бинарного таргета.

## 4. Per-type Results
Наблюдается следующее распределение обнаруженных аномалий по типам:

| Anomaly type | IF Detected / Total | IF Recall | Baseline Recall |
|--------------|---------------------|-----------|-----------------|
| SPEED_ANOMALY | 25 / 40 | **62.5%** | 100.0% |
| LARGE_TIME_GAP | 7 / 40 | **17.5%** | 0.0% |
| GPS_ACCURACY_DEGRADATION | 10 / 40 | **25.0%** | 0.0% |
| IRREGULAR_SAMPLING | 10 / 40 | **25.0%** | 100.0% |

## 5. Rule Baseline Comparison
В качестве rule-based baseline было сохранено правило `max_speed_mps > 15.0`.
**Ограничения baseline:** правило непосредственно соответствует существующему Stage 6 speed criterion, поэтому оно имеет преимущество предметного знания относительно полностью unsupervised Isolation Forest. Это не универсальный anomaly detector.

**Вывод:** На данном synthetic benchmark rule-based baseline показывает более высокий общий Recall, тогда как Isolation Forest обнаруживает часть аномалий, не определяемых speed threshold (например, `LARGE_TIME_GAP` и `GPS_ACCURACY_DEGRADATION`). Результат не следует интерпретировать как доказательство превосходства одного подхода над другим на реальных GPS-данных.

## 6. Sensitivity Analysis (Проблема корреляций)
Для проверки влияния избыточных признаков (высокая корреляция `average_accuracy_m` и `max_accuracy_m`) проведен анализ чувствительности:
- Модель на всех 7 признаках: ROC-AUC = 0.9189
- Без `average_accuracy_m`: ROC-AUC ≈ 0.8375
- Без `max_accuracy_m`: ROC-AUC = 0.9495 (Recall ≈ 44.37%)

> **Важно:** Sensitivity analysis является post-hoc анализом и не использовался для выбора основной модели или threshold. Основной эксперимент остаётся моделью на всех 7 заранее определённых признаках.

## 7. Methodological limitations
- **Synthetic Benchmark**: Данные аномалии сгенерированы программно. Алгоритм обнаруживает созданные сценарии статистической атипичности.
- **Dependence**: 40 NORMAL test tracks являются источниками для 160 anomaly variants. Поэтому 160 anomaly rows != 160 independent test observations. Recall по anomaly types следует интерпретировать как результат synthetic benchmark с source-track dependence.
- **Generalization**: Высокие метрики на synthetic benchmark не означают высокую эффективность обнаружения реальных GPS-аномалий.
