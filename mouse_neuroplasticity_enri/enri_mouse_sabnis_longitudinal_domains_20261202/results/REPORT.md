# Sabnis: продольный прогноз доменных баллов

Независимые данные Sabnis; внешняя пятиблочная проверка по MouseID. Все преобразования и EFA внутри train. Модели Ridge alpha=1, без настройки на тесте.

## Аудит

| cohort      | stage    |   rows | details                                                                             |   mice |   pairs |
|:------------|:---------|-------:|:------------------------------------------------------------------------------------|-------:|--------:|
| DO_clinical | eligible |    291 | input=500; same_visit_extra_rows=3; interval_weeks_min_median_max=3.00/13.71/36.86  |    107 |     184 |
| B6_video    | eligible |    226 | input=639; same_visit_extra_rows=1; interval_weeks_min_median_max=20.00/26.00/75.00 |    106 |     120 |
| DO_video    | eligible |    291 | input=500; same_visit_extra_rows=3; interval_weeks_min_median_max=3.00/14.00/37.29  |    107 |     184 |

## Число факторов

| cohort      |   fold |   pa_k |   fitted_k |
|:------------|-------:|-------:|-----------:|
| DO_clinical |      1 |      1 |          1 |
| DO_clinical |      2 |      2 |          2 |
| DO_clinical |      3 |      2 |          2 |
| DO_clinical |      4 |      2 |          2 |
| DO_clinical |      5 |      2 |          2 |
| B6_video    |      1 |      3 |          3 |
| B6_video    |      2 |      2 |          2 |
| B6_video    |      3 |      3 |          3 |
| B6_video    |      4 |      2 |          2 |
| B6_video    |      5 |      3 |          3 |
| DO_video    |      1 |      3 |          3 |
| DO_video    |      2 |      4 |          4 |
| DO_video    |      3 |      2 |          2 |
| DO_video    |      4 |      4 |          4 |
| DO_video    |      5 |      2 |          2 |

## Прогноз доменов

| cohort      | model                           |   tasks |   mean_MAE |   mean_RMSE |   mean_R2 |   mean_Spearman |   mean_skill |   wins_vs_persistence |
|:------------|:--------------------------------|--------:|-----------:|------------:|----------:|----------------:|-------------:|----------------------:|
| B6_video    | AR_OLS                          |      13 |     0.6792 |      0.8224 |    0.1925 |          0.4726 |       0.1554 |                    11 |
| B6_video    | AR_Ridge                        |      13 |     0.6795 |      0.8222 |    0.193  |          0.4726 |       0.155  |                    11 |
| B6_video    | AR_age_interval                 |      13 |     0.6823 |      0.826  |    0.18   |          0.4724 |       0.1528 |                    12 |
| B6_video    | Ridge_all_age_interval          |      13 |     0.6874 |      0.8407 |    0.1493 |          0.4717 |       0.1468 |                    12 |
| B6_video    | Ridge_all_age_interval_sex_diet |      13 |     0.6955 |      0.8456 |    0.1377 |          0.4607 |       0.1358 |                    11 |
| B6_video    | persistence                     |      13 |     0.8054 |      1.0062 |   -0.242  |          0.4726 |       0      |                     0 |
| B6_video    | train_mean                      |      13 |     0.8012 |      0.9524 |   -0.0717 |        nan      |      -0.0068 |                     6 |
| DO_clinical | AR_OLS                          |       9 |     0.6089 |      0.7168 |   -0.0315 |          0.1473 |       0.3154 |                     9 |
| DO_clinical | AR_Ridge                        |       9 |     0.6088 |      0.7167 |   -0.0313 |          0.1473 |       0.3153 |                     9 |
| DO_clinical | AR_age_interval                 |       9 |     0.5688 |      0.6908 |    0.0519 |          0.2936 |       0.3598 |                     9 |
| DO_clinical | Ridge_all_age_interval          |       9 |     0.5713 |      0.696  |    0.037  |          0.2811 |       0.3576 |                     9 |
| DO_clinical | Ridge_all_age_interval_sex_diet |       9 |     0.5677 |      0.6907 |    0.0541 |          0.2792 |       0.3613 |                     9 |
| DO_clinical | persistence                     |       9 |     0.8798 |      1.1452 |   -2.0328 |          0.1473 |       0      |                     0 |
| DO_clinical | train_mean                      |       9 |     0.614  |      0.7163 |   -0.0356 |        nan      |       0.3069 |                     8 |
| DO_video    | AR_OLS                          |      15 |     0.6963 |      0.8807 |    0.2736 |          0.5572 |      -0.017  |                     8 |
| DO_video    | AR_Ridge                        |      15 |     0.6972 |      0.8808 |    0.2739 |          0.5572 |      -0.0186 |                     8 |
| DO_video    | AR_age_interval                 |      15 |     0.7008 |      0.8874 |    0.2618 |          0.5439 |      -0.025  |                     8 |
| DO_video    | Ridge_all_age_interval          |      15 |     0.7006 |      0.887  |    0.26   |          0.5377 |      -0.0232 |                     8 |
| DO_video    | Ridge_all_age_interval_sex_diet |      15 |     0.6751 |      0.8523 |    0.3186 |          0.5869 |       0.0067 |                    10 |
| DO_video    | persistence                     |      15 |     0.704  |      0.942  |    0.1305 |          0.5572 |       0      |                     0 |
| DO_video    | train_mean                      |      15 |     0.9472 |      1.091  |   -0.0604 |        nan      |      -0.4328 |                     3 |

Положительный skill = улучшение относительно persistence. Усреднение по задачам fold × фактор; номера факторов локальны, их нельзя отождествлять между fold. При PA=0 принудительный один фактор только исследовательский.

## Прогноз FI

| cohort      | model                   |   n_mice |   n |    MAE |   RMSE |      R2 |   Spearman |
|:------------|:------------------------|---------:|----:|-------:|-------:|--------:|-----------:|
| B6_video    | FI_age_interval         |      106 | 120 | 0.0399 | 0.0507 |  0.6272 |     0.783  |
| B6_video    | FI_domains_age_interval |      106 | 120 | 0.041  | 0.0517 |  0.6125 |     0.7807 |
| B6_video    | FI_only                 |      106 | 120 | 0.0502 | 0.0636 |  0.414  |     0.6846 |
| B6_video    | FI_plus_domains         |      106 | 120 | 0.05   | 0.064  |  0.406  |     0.6701 |
| B6_video    | domains_only            |      106 | 120 | 0.0545 | 0.0687 |  0.3168 |     0.5721 |
| B6_video    | persistence             |      106 | 120 | 0.0699 | 0.0877 | -0.1152 |     0.6907 |
| B6_video    | train_mean              |      106 | 120 | 0.0699 | 0.0845 | -0.035  |    -0.2363 |
| DO_clinical | FI_age_interval         |      107 | 184 | 0.0662 | 0.0828 |  0.028  |     0.2248 |
| DO_clinical | FI_domains_age_interval |      107 | 184 | 0.064  | 0.0813 |  0.062  |     0.2902 |
| DO_clinical | FI_only                 |      107 | 184 | 0.069  | 0.0841 | -0.0032 |     0.1068 |
| DO_clinical | FI_plus_domains         |      107 | 184 | 0.0678 | 0.0831 |  0.0219 |     0.1671 |
| DO_clinical | domains_only            |      107 | 184 | 0.068  | 0.0836 |  0.0079 |     0.1056 |
| DO_clinical | persistence             |      107 | 184 | 0.0842 | 0.1059 | -0.5911 |     0.1716 |
| DO_clinical | train_mean              |      107 | 184 | 0.0694 | 0.0844 | -0.0105 |    -0.1387 |
| DO_video    | FI_age_interval         |      107 | 184 | 0.0625 | 0.0784 |  0.0085 |     0.1287 |
| DO_video    | FI_domains_age_interval |      107 | 184 | 0.0635 | 0.0805 | -0.044  |     0.01   |
| DO_video    | FI_only                 |      107 | 184 | 0.0625 | 0.0783 |  0.0119 |     0.1399 |
| DO_video    | FI_plus_domains         |      107 | 184 | 0.0633 | 0.08   | -0.0316 |     0.0335 |
| DO_video    | domains_only            |      107 | 184 | 0.0645 | 0.0806 | -0.0458 |    -0.1318 |
| DO_video    | persistence             |      107 | 184 | 0.0771 | 0.0999 | -0.6083 |     0.1837 |
| DO_video    | train_mean              |      107 | 184 | 0.0636 | 0.0793 | -0.0129 |    -0.1592 |

DO clinical: CFI/FIs; видео: опубликованный CFI_norm (не независимая клиническая оценка на каждый визит; особенно B6). Проверять происхождение FI перед биологическими выводами.

Кривые обучения меняют число мышей только для регрессии при фиксированной EFA обучающего fold. Оценка условна на наличии последующего визита; наблюдения одной мыши зависимы. Метрики по парам, не по независимым животным. Возраст DO clinical привязан к первому AgeW и календарному времени, возможна ошибка абсолютного возраста. Домены Sabnis не тождественны D1–D3.
