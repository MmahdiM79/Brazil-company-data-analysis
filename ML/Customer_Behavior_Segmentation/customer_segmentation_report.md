# Customer Segmentation Using RFM and Behavioral Features

## Project Progress Report

## 1. Project Objective

The objective of this project is to segment e-commerce customers into
groups with similar purchasing patterns. The analysis uses
customer-level features derived from order and product data, followed by
K-Means clustering.

Two feature perspectives were explored:

1.  **RFM segmentation**, based on Recency, Frequency, and Monetary
    value.
2.  **Behavioral segmentation**, using additional measures of purchasing
    and product-category diversity.

The goal is to compare these feature sets and understand how they affect
the resulting customer groups.

## 2. Data and Database Preparation

The project was implemented in Python using data stored in SQLite.

The database includes the following main tables:

-   `dim_customer`
-   `dim_product`
-   `fact_order`

The order data contained:

  Data stage           Number of orders
  ------------------ ------------------
  Total orders                   99,441
  Delivered orders               96,476

After applying the customer-level filtering and feature-preparation
steps, the modeling dataset contained **93,358 customers**.

Product-category information was not available for every product record.
The analysis encountered 1,559 missing category names, and the product
data contained 110,197 rows in the relevant join context. Missing
category information should be considered when interpreting
category-based behavioral features.

## 3. Feature Engineering

Customer-level features were constructed from purchasing history.

### 3.1 RFM Features

The RFM feature set consisted of:

-   **Recency:** time since the customer's most recent purchase,
    measured relative to the analysis reference date.
-   **Frequency:** number of orders placed by the customer.
-   **Monetary:** total monetary value associated with the customer's
    purchases.

These features represent three complementary dimensions of customer
activity: how recently a customer purchased, how often they purchased,
and how much they spent.

### 3.2 Additional Behavioral Features

A second feature set extended RFM with behavioral measures, including:

-   `TotalItems`
-   `ProductDiversity`
-   `CategoryDiversity`

These features were intended to capture the breadth of a customer's
purchasing behavior, beyond transaction recency, frequency, and monetary
value.

## 4. Clustering Method

K-Means was used to generate customer segments.

Two feature configurations were compared:

1.  K-Means using the RFM features.
2.  K-Means using the behavioral feature set.

The number of clusters was evaluated using the silhouette score. The
best reported configuration for both feature sets was **K = 2**.

## 5. Model Comparison

### 5.1 Silhouette Scores

  Feature set     Selected K   Silhouette score
  ------------- ------------ ------------------
  RFM                      2             0.7069
  Behavioral               2             0.6753

The RFM configuration achieved the higher silhouette score in the
reported comparison. This indicates stronger separation under the
silhouette criterion for the tested configurations. It does not, by
itself, establish that RFM segments are more useful for every business
objective.

### 5.2 RFM Cluster Profiles

The reported RFM solution produced two highly imbalanced clusters:

  Metric                         Cluster 0   Cluster 1
  ---------------------------- ----------- -----------
  Number of customers                2,801      90,557
  Share of modeled customers          \~3%       \~97%
  Median Recency                       199         219
  Median Frequency                       2           1
  Median Monetary                   225.55      105.39

Cluster 0 contains a relatively small group of customers with higher
median Frequency and Monetary values and lower median Recency than
Cluster 1.

Cluster 1 contains the large majority of modeled customers and has lower
median Frequency and Monetary values, alongside higher median Recency.

These are descriptive interpretations of the reported medians. More
detailed profiling would be needed before assigning formal business
labels to the clusters.

## 6. Interpretation

The RFM K-Means solution achieved a silhouette score of 0.7069, compared
with 0.6753 for the behavioral feature set. Based on this metric, RFM
provided the stronger separation in the experiments completed so far.

The RFM solution also revealed a pronounced imbalance: approximately 3%
of customers were assigned to Cluster 0, while approximately 97% were
assigned to Cluster 1.

The smaller cluster has higher median order frequency and monetary
value, suggesting that it represents a more active or higher-value group
in the observed data. The larger cluster represents the broad majority
of customers, with lower median purchase frequency and monetary value.

However, cluster size imbalance is important. It should be investigated
to determine whether it reflects genuine customer heterogeneity, the
influence of feature distributions, or the behavior of K-Means under the
selected preprocessing and feature scaling.

## 7. Current Results and Limitations

The following results have been established:

-   The modeling dataset contains 93,358 customers after filtering.
-   The RFM K-Means configuration achieved a silhouette score of 0.7069
    at K = 2.
-   The behavioral-feature configuration achieved a silhouette score of
    0.6753 at K = 2.
-   The RFM solution produced clusters of 2,801 and 90,557 customers.
-   The RFM cluster medians show differences in Recency, Frequency, and
    Monetary value.

The current results do not yet establish the business value or long-term
stability of the segments. The missing product-category information may
also affect the interpretation of behavioral features.

## 8. Suggested Next Steps

1.  **Review feature scaling:** confirm that all clustering features
    were scaled appropriately before K-Means.
2.  **Inspect cluster distributions:** examine the distributions of
    Recency, Frequency, Monetary, and behavioral features within each
    cluster, not only their medians.
3.  **Investigate cluster imbalance:** determine which features most
    strongly distinguish the small cluster from the large one.
4.  **Profile behavioral clusters:** produce the same customer counts
    and feature summaries for the behavioral-feature solution.
5.  **Check robustness:** assess whether the segmentation remains
    similar under different random seeds and nearby values of K.
6.  **Translate segments into business descriptions:** assign labels
    only after reviewing the complete profiles and validating that the
    groups support meaningful actions.

------------------------------------------------------------------------

*This report covers the customer-segmentation project only. It records
the results available so far and does not include the separate monthly
demand-forecasting work.*
