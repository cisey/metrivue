# AdSense earnings change / Gelir farkı analizi

Within Overview → Weekly performance → Earnings change (Gelir farkı analizi), the same two already loaded, equal-length AdSense site periods are compared. No extra Google request is made.

- Earnings = AdSense page views × ad impressions per page × impression RPM / 1000.
- Each contribution is the mean marginal difference across all six permutations of the three factors (Shapley); exact rational arithmetic adds up to the reported earnings difference. Display values are rounded. This is **mathematical decomposition, not causal inference**.
- Only complete values with exact verified request site/account, response periods, units, matching currency and row counts are considered. Negative earnings (possible adjustments), invalid counts, missing data and inconsistent values suppress decomposition. If page views or ad impressions are zero and the earnings are consistently zero, the observed total difference is still shown, with undefined factors unavailable.
- The existing weekly sample uses synthetic earnings of 12 → 9 USD, with views increasing and monetization factors falling. It remains explicitly SAMPLE/TEMSİLİ.
- The same local report exports include an appended analysis section. No profile data goes to a new service; exports remain private local files and the existing safety guards apply.

Official Google contextual guidance:
- https://support.google.com/adsense/answer/16906816 (site-level diagnosis, begin with page traffic and ad delivery)
- https://support.google.com/adsense/answer/112030 (page RPM definition)
- https://developers.google.com/adsense/management/reference/rest/v2/ReportResult (response date, units, row contract)

This functionality does not evaluate a policy issue or prove an ad placement, technical change, or any other event caused an earnings change. Real Google account acceptance remains separate.
