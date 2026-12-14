8:42 AM

- **Q1 — Flat 4% vs. DGS3MO Cash-Rate Bias:**

  - **Total return / CAGR (and vs. 1.0x buy-and-hold):** Flat 4% is **flattering** to the strategy (leaving 1.0x buy-and-hold unchanged).
  - **Magnitude (constant-exposure approx.):** Average cash weight is 

```
        1−0.8=0.2x1 - 0.8 = 0.2\text{x}1−0.8=0.2x
      
```

 over a 

```
        +1.1%/yr+1.1\%/\text{yr}+1.1%/yr
      
```

 rate gap (

```
        4.0%−2.9%4.0\% - 2.9\%4.0%−2.9%
      
```

), adding 

```
        0.2×1.1%=+0.22%/yr0.2 \times 1.1\% = +0.22\%/\text{yr}0.2×1.1%=+0.22%/yr
      
```

, or **~+1.5 pp** additive over 7 years (**~+2.0–2.7 pp** compounded at 10–14% CAGR).
  - **Time-varying covariance effect:** The true bias is larger—likely **+2.5 to +3.5 pp**—because vol-targeting holds more cash (lower exposure) during high-vol 2020–2022 when flat 4% overstated near-0% T-bills by +2–4%/yr, and holds less cash (or borrows) during calmer 2023–2026 when flat 4% understated ~5% T-bills by -1%/yr.
  - **Note on Sharpe / excess return (

```
        Rp−rfR_p - r_fRp​−rf​
      
```

):** Opposite sign—flat 4% **penalizes** cumulative excess return by 

```
        −0.8×1.1%×7≈−6.2 pp-0.8 \times 1.1\% \times 7 \approx \mathbf{-6.2\text{ pp}}−0.8×1.1%×7≈−6.2 pp
      
```

 because the 0.8x risky leg faces a higher hurdle rate.
- **Q2 — Free, Currently Working Endpoints & Rate Limits:**

  - **(a) Futures term structure / carry** (caveat: CME /ftp/settle/ was retired Apr 2024[[1](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQEszY-kxC4CTBihPEN-Ai0zno4jiqo2nkeaXKOQjN9qKYK_g_0ykHOUyPnOxF8O7d-odvM22HrH_g-va0hgGJpDq8rIc9bG3K5-L_si7bAdJwiHSMN1IB_zrLwG8fhwLmhUIsU52ndOYBDJJmDgW7fso-l8IxWL4DI%3D)], EIA NYMEX futures RCLC1–4 / RNGC1–4 stopped updating Apr 5, 2024[[2](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQH_0TVD4-_s8K-2M65oyYpCaEj1-HvwdBWtIdd9kKy78tpnxC_wMjaQd2d2uONz13N_WjvSdEnW5GKJJm5oURvJqG5WDQDSLmSbwAfNmHnfctfvuRuqAw2WHDSEurRK-ki2XTGcfwPKitNSbpe7mpwBRthS6AlBb28Kpnas6BrWt9vNOpBLDl38au875uLtQ-f5IBz01CijTycuPfJRfIhmxQ%3D%3D)], and Quandl CHRIS is frozen; no free historical CME/ICE full-curve feed remains):

    - **Cboe VIX (VX) full curve (live):** [https://cdn.cboe.com/data/us/futures/market_statistics/historical_data/VX/VX_{YYYY-MM-DD}.csv](https://www.google.com/url?sa=E&q=https%3A%2F%2Fcdn.cboe.com%2Fdata%2Fus%2Ffutures%2Fmarket_statistics%2Fhistorical_data%2FVX%2FVX_%7BYYYY-MM-DD%7D.csv) ({YYYY-MM-DD} = 3rd-Wednesday expiry date; returns daily Close/Settle/Open Interest per contract)[[3](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQGfIMS0joRov4y6ydkOUC8R_s6V6569YxJr1njiIS9GFBfH0XW763bMAc4E1Es91Ixf-lXW7phcGKv2yqObZKblF1iWsuVx32K_fCCyb9aOYVQwtblh-nefTEF_Lb09jaSVfDHbx90A)][[4](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQF-3xOqyUp0aTCMlgaNiHuKryxMePTC1EB4L2e9r6QoyVAlcfe37FjOxJAIfuRztTagijqHRu9py2fZRVYUagNz9riLibK-HkT2z1Io7lyUDDtlAxHX02d0fSzRbGbBj-RJB3I1R3cVDbzSzfIoxocKI3zXAU4ofRXcORfWWi_uQcDgXPfigeFrmCINrfRn71rI)].
    - **Yahoo Finance v8 (front =F + active contract months; expired contracts often pruned):** [https://query1.finance.yahoo.com/v8/finance/chart/{TICKER}?period1={UNIX_START}&period2={UNIX_END}&interval=1d](https://www.google.com/url?sa=E&q=https%3A%2F%2Fquery1.finance.yahoo.com%2Fv8%2Ffinance%2Fchart%2F%7BTICKER%7D%3Fperiod1%3D%7BUNIX_START%7D%26period2%3D%7BUNIX_END%7D%26interval%3D1d) (e.g., CL=F, SIH27.CMX)[[5](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQHrjPwrcQtYpNPmd7C5V4iOCIwskjvC_Y1KlyjbOz1zoOdbOGTc8EEzORajsITERg4o_dReZqeH_frfst4-C9X9-Dmg82_sNCkHlxrYiL8_00n4BK1H-9uxWAvtxT90UjHIU_s1I_Dpo5o9mS4WmPJJ38OWSw7mTV1YC3jpZ7-d6Q%3D%3D)][[6](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQEZEMjHWJpeaw3heoxFGed81Adlq9-0ei-_doaSzRQfVDccLpz7wTMq8uEuB2fCAlpOX0lxRLm26qOdd30X1-OEp9-3K-qJsVMILtU4ppOEUgHPk9ByGQ7Wn9_VTCpqEw%3D%3D)]; requires a browser User-Agent header and self-throttling (~1 req/s to avoid HTTP 429)[[7](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQH5uuY3R4ZQ1ll0ik3aqA0PCJ9syyAmfGCpodXQlgN_Fj9uuuEnse3Y_oqoBmDN2gLSFMxaaxaKQWm4wsKWuyCfamSK6Sc72Gc7OfDKjye8Dm0E2xhhZc0dt3m8mJthVd2bxc9Ix9J6hK6U1HEY92A%3D)][[8](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQE9-CFeATw-E95q8XklMB4lEQDny5-gtkd_rrf-Di6FP5cdBP0vME1ZTLON_vg5xHRznHHKK0Xt02FKGN5-_qqdrKcaVNGGXFLYuiwPk4NIgUwdPcad8zIH3aS8bKb05piGBVB_Jwfzo2SuwUJPdNp4bvCHBVymS72Rl_ts5qGILtBWDYjIZy4PFIJXG2eokWAq5o2P7w%3D%3D)].
    - **Stooq (continuous series e.g. cl.f, ng.f):** [https://stooq.com/q/d/l/?s={TICKER}&d1={YYYYMMDD}&d2={YYYYMMDD}&i=d&apikey={KEY}](https://www.google.com/url?sa=E&q=https%3A%2F%2Fstooq.com%2Fq%2Fd%2Fl%2F%3Fs%3D%7BTICKER%7D%26d1%3D%7BYYYYMMDD%7D%26d2%3D%7BYYYYMMDD%7D%26i%3Dd%26apikey%3D%7BKEY%7D)[[9](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQHZVlUfsCQZEKbsjc9fchLt4Bkn0Eo_ua5PdVDVc2F8VCuCypYxu-O4KTFxYMW9pRMEk-Zg4dmJY7B4RuiMs-UGJyeGFDnaKrXhMNQ80_TjHNjib36Isrk7ZTnSzHF3Fv-E9WeKMX3X_2qCu4Wtt_f18x4gHIQ%3D)][[10](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQGmfprn7Ejp2lXCZZ0Pf0yEvI3g5xv7uLTduDJvLIsSFqcXNQqVu1yq8P4_tQ9oAe2taUAIpjwRIdLyveY9YMvWkfeKsfGm3RFsASHnnu_z3d91dHcsLDKjIDBISAGKisE8_3xs5_XFaJI6JYnitDF48phzRhCEYN9mbisTt-PsiVCN3g%3D%3D)]; since Apr 2026 requires a free CAPTCHA/email-issued apikey and enforces a daily hit quota[[9](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQHZVlUfsCQZEKbsjc9fchLt4Bkn0Eo_ua5PdVDVc2F8VCuCypYxu-O4KTFxYMW9pRMEk-Zg4dmJY7B4RuiMs-UGJyeGFDnaKrXhMNQ80_TjHNjib36Isrk7ZTnSzHF3Fv-E9WeKMX3X_2qCu4Wtt_f18x4gHIQ%3D)][[11](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQEK2XHD9_wcrumJ-W03Kc16nBzJOr6gee3aX4MAtXY-E8guC3nuIfj-_X7TYPrc506kJ6H6nP2SbhvcAVHBzHyArbctYAwTptwdiL1PJjiLQY8umby_H9S9Nd0ppg%3D%3D)].
  - **(b) Perpetual funding rate history:**

    - **Binance USDS-M:** GET https://fapi.binance.com/fapi/v1/fundingRate?symbol={SYMBOL}&startTime={MS}&endTime={MS}&limit=1000 (default 500, max 1000)[[12](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQFCCjQDJ228LSH7iPKr130mn-3eFjuPXa_CMAuYXpHYX-t-ZE-R-2Rx689fhr3qgSODaNTt4NmQ9Qxu3SV-I94Nw-UVOqYxGNZKKGao8zb34ldFgLxMfsASERwH0wBlj8QpahVhUmyhIqVa-4rU1nzjHYFW8KuUk3S6x-IKoXGnt7OMQMtKMOFzCKqJixcgE-bXYdoWeUMW3N8MC3EBBFcJ5RAIsq9PV9pjhgjw0Ys%3D)][[13](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQE9T8gbhR1SzRkesfT4Xg2APr3pKwyx7ZGv1xZZ5PQyddzKpPLiNbkkmbEGUgCxo47sJAxMwRuBFcIriDueEZ7C2NvKv6yhQlaqLyoRhljvue30efgzH_MpaFEfDWB2PPMj_kDa90SSo40dYteQtS7hjxadqsgaE8bY-JtAjTc3HE1TnW-d30up95qWd9iKD8fc2eeW17zQFA%3D%3D)]; shares **500 req / 5 min / IP** with GET /fapi/v1/fundingInfo when limit <= 200 (heavier weight for larger limits; ignoring HTTP 429 escalates to HTTP 418 IP ban)[[12](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQFCCjQDJ228LSH7iPKr130mn-3eFjuPXa_CMAuYXpHYX-t-ZE-R-2Rx689fhr3qgSODaNTt4NmQ9Qxu3SV-I94Nw-UVOqYxGNZKKGao8zb34ldFgLxMfsASERwH0wBlj8QpahVhUmyhIqVa-4rU1nzjHYFW8KuUk3S6x-IKoXGnt7OMQMtKMOFzCKqJixcgE-bXYdoWeUMW3N8MC3EBBFcJ5RAIsq9PV9pjhgjw0Ys%3D)][[14](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQHBK4-AoWhRUJRYro0plG8TLYb8ShFq0aqakQvnEeAKhLxNTkQxbL6I3hW1ybDXy8S4rXpGMx-u_tsHl_sIGrz2y40BAh2EV_CAh8S_NctQ8Fedlp5mA-eaG8sjTHdXeyAzuAdm7DjQHUeZPJJlC0hT5g8SB8CrSW6crvZ7idnS)].
    - **Bybit V5:** GET https://api.bybit.com/v5/market/funding/history?category=linear&symbol={SYMBOL}&startTime={MS}&endTime={MS}&limit=200 (category: linear or inverse; max limit=200; startTime requires endTime)[[15](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQHs49dHqZCcdCoAUqaNxBMdTqdYGEplA_XY0C_S1DSZ0z2pLIas0i6WycpHS5KT1hbAhpdPEgKSUkIGc7vAoqf7IJK0Wc0y4Nlv6a8zqIdCoaAaR3qqU0xb4X94VBSDyAtBPTj19OXa3qNCVro_QtLjoOo9QHN6ZQ%3D%3D)]; market IP ceiling **600 req / 5 s** (exceeding triggers HTTP 403 10-min block; per-endpoint throttle returns retCode: 10006)[[16](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQG3RVFzcYnvtqxiiDRa4bw9QDNZ4CCwIAyfpDQYLhKNtoj0eW9aywvoUYn-2MchhCLjKMAPoFVOtxw8t5DnRMUFeAGxObZ-gU7d0mMBizyzFoy5uBXeP19BVUhuJcp-Rh_8QCb__ioJ4jA%3D)][[17](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQEG3TED0KP5C17J0I24FsykCMH0DuzMqnBTY7j6p5DoAwQmV72wHOoVbDnGtbb_DDl6E2aBh6TCXty6MWpNu-YiftRFVd-4fMbDuuyxVyD9EY4rmvSv5x9ChoAS)].
  - **(c) Treasury yield curve / roll-down:**

    - **U.S. Treasury CSV (no key, full CMT curve 1990–present):** [https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{YEAR_OR_ALL}/all?type=daily_treasury_yield_curve&field_tdr_date_value={YEAR_OR_ALL}&page&_format=csv](https://www.google.com/url?sa=E&q=https%3A%2F%2Fhome.treasury.gov%2Fresource-center%2Fdata-chart-center%2Finterest-rates%2Fdaily-treasury-rates.csv%2F%7BYEAR_OR_ALL%7D%2Fall%3Ftype%3Ddaily_treasury_yield_curve%26field_tdr_date_value%3D%7BYEAR_OR_ALL%7D%26page%26_format%3Dcsv) (also XML at .../interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value_month={YYYYMM})[[18](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQHQqnJUHPR2wsQIugaGS7VPFTeSKOn-h81kOBqVOBCayv8nAXXUhvFtCAo24D0vwYheT-ml2ZMzO1-m-5z383pBTc28QkuMhBCILKimS6l2v-PgbaZuyft91_ZBdF7hNPQcyUEmgJW5MUBcinQF81VmPZoHWh0%3D)][[19](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQH32SWG3zPxrM-6iRHGeCoZayg4NKlYLPwOg6Y283-L_E7D6ZR4-wXY-4vTRzpUDhED5YunSkOuXgOzz7lCkUhAh5bW1NkSmvYkwgyJeFJQ87dnbCANBYc0cH2Dz21egSP2m9BfMWiTbU_0-w9Mk9qxvdgRQG24oiTL_JxocncJm1K7FLrsw6MWSUsrucgYJYN37jPY3h6ZWE0zH_-1-doLkejf7VS7CBY%3D)][[20](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQHg_MMCah4LWuaqesbB8p0ENmk3bm9068vMB3z6-8ux72RNHIwSRyGON0KC7fCz91lqOpsigQuzFSNCXNxf1RQPwpeJUVThcBLhgcGwrvUlcRo2IrXVz49JNysUbuuoHa4Wn1u2IgML-Uly9q-tnY-HctTQOK_uCnIH03Fe_yKQE5Dar7fIskgAuP5H66YnmaRUm-KyGotwTVx-)].
    - **FRED CSV (no key):** [https://fred.stlouisfed.org/graph/fredgraph.csv?id={SERIES_ID}](https://www.google.com/url?sa=E&q=https%3A%2F%2Ffred.stlouisfed.org%2Fgraph%2Ffredgraph.csv%3Fid%3D%7BSERIES_ID%7D) (e.g., DGS1MO, DGS3MO, DGS2, DGS10, DGS30)[[21](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQFZiT1WXNHVl0D4aeb64iIJA2ZeHPKRJUGpfdF92TomBU_tuyXGFStL6qi6RJZ3o5y6x1ZvA0-2ZI7T-9RvY_nZolIk2pnJgFgw9SUj75c24AJQFSLn61FBQyr6o7BQMA-FADaxuPIYqT_4r_phFUAa)].
    - **FRED REST API (free key):** [https://api.stlouisfed.org/fred/series/observations?series_id={SERIES_ID}&api_key={KEY}&file_type=json](https://www.google.com/url?sa=E&q=https%3A%2F%2Fapi.stlouisfed.org%2Ffred%2Fseries%2Fobservations%3Fseries_id%3D%7BSERIES_ID%7D%26api_key%3D%7BKEY%7D%26file_type%3Djson)[[22](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQHXout50sTw60kwu8L7SSdkiC7B94q8Pd2bsdwK6RtaYGQCLpXeLwx15de0DvBUbEZ-EXg3bQeBwKNfsqV-BNS3CThT0MUUFYrr8K0yxvapvUVEUxViE1jfF7tw_F4hpq1eW9ssRUiqbgqeBDbAyUauPA%3D%3D)]; strictly enforced **120 req/min** per key and **2 req/s** micro-burst cap (immediate HTTP 429)[[23](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQFBsiRPhYYcfp0Vurpu1R4nilJGEwijlpXL4SLJJjmkduBqvg4MuoH3UwBLSOS_NBfk4Fn3sJPwaGKd75ajb2NtFvC09t9q7WQ_l9SjnDkLGrhCvzssIWRN0tF2C29jLhd2Fm8t_TA5YZI5AaqGPkvWaZb8VbsNG9AcP9s-XONKxFi7yAj_53O5)].
  - **(d) CFTC COT:**

    - **Socrata REST API (SODA 2.1 / 3.0):** GET https://publicreporting.cftc.gov/resource/{DATASET_ID}.json?$where=...&$order=report_date_as_yyyy_mm_dd&$limit=50000&$offset=0 (or .csv; SODA 2.1 has no hard $limit ceiling)[[24](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQFo94qsgKPrKgHHknCxs5oAGUeCi26QmEmCFWfri_bo8LvbzuigXkjvANds-fXNQPUyTKW_bOi1AgnGI-AGe-ErAMps1gylIBZbI5hLBq7708ati8ipQcKmNFk6pvduzu5jIu1FAtw%3D)][[25](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQE_fP5x9FR6PP1lBhfhwJD823GBD3MXm-lsHi8aJimL8bfa3Icu6g1Q2zHKW20y9Xew54sni8UeWIir8dFjB8RXKTxgrCC_bX5Cp7J6txMyZ2EL2yDwBDOnrEnxCRsEhGTQf1qS6g%3D%3D)][[26](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQEZ2IPryrhOavwl6zOTzrcGEXQRptGu9OIFCUeueM_AEKmhThTjbruiaJ64ZYui0RoBCJjcmC-NEe5EVj3GRJRz37ZnCew5R45yg11LNqN7niRtnQHpGXS1LI7RAyehit_5pYJI2UNRQgDBcbxzdIDfd_MHc0Kxt7DTt3eLAuiuclTO9C95yZZ9NGKyxfYM-M52Uj2b7y0_dwj1RQ%3D%3D)]; IDs: Legacy Futures 6dca-aqww, Legacy Combined jun7-fc8e, Disagg Futures 72hh-3qpy, Disagg Combined kh3c-gbw2, TFF Futures gpe5-46if, TFF Combined yw9f-hn96, CIT 4zgm-a668[[24](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQFo94qsgKPrKgHHknCxs5oAGUeCi26QmEmCFWfri_bo8LvbzuigXkjvANds-fXNQPUyTKW_bOi1AgnGI-AGe-ErAMps1gylIBZbI5hLBq7708ati8ipQcKmNFk6pvduzu5jIu1FAtw%3D)]. Rate limit: anonymous shared IP pool (HTTP 429); free X-App-Token header grants **1,000 req / rolling hour**[[27](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQE3Hq7To9ttuag6hXU17AQwgUGXn95jgcSzpHMMoSnWmH83W2oTLxvbVnQwBjaUwZGvt1UAPTNf1W8EqRJlsNzjWGRdH4Qz2akn5XVfCjqlNTZ103dj7hG1tjc3JP1CtdC4Jkhe1RZeHeUrr6U%3D)][[28](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQGs0NBeWbtGW1IRkgYdGvVtEZHSF_5Rq26jAq1Zn_J_lLdxSD2wPtBrhejwapHrhMZ06ZUD0xd60xPrzg5SP5n8zjmkQk3Dq8csngcjFnUU5i8hWTRxfeBsFXwekmOmtw9Zqg%3D%3D)][[29](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQGNNLaM36am1ac5Wts_xJzQinGmd0iWd3arhu9QPW-uEf27QoFsnqjpbVnIcX1-AqrLc9hr0aRTakLFcQYuH43XcAkFKw4VB-9AWtXNjGaXxF7vtQTQhqqn6a4VGUamTHkrzZSW8QCYXlbEyg%3D%3D)].
    - **Bulk ZIP archives (no rate limits):** [https://www.cftc.gov/MarketReports/CommitmentsofTraders/HistoricalCompressed/index.htm](https://www.google.com/url?sa=E&q=https%3A%2F%2Fwww.cftc.gov%2FMarketReports%2FCommitmentsofTraders%2FHistoricalCompressed%2Findex.htm).
- **Q3 — Cross-Sectional Market-Neutral Book (

```
        N=2–9N = 2\text{–}9N=2–9
      
```

 per class):**

  - **Not worth running within-class:** With 

```
        N=2–9N = 2\text{–}9N=2–9
      
```

, top/bottom legs hold 1–3 assets—dominated by single-name idiosyncratic variance, discrete/noisy rank correlations, and excessive rank-flip turnover costs.
  - **Pooling across the 7 classes as-is also fails:** Raw cross-sectional ranks will trivially turn into a static vol-level bet (e.g., perpetually long CRYPTO / short BOND on momentum, or vice versa on low-vol) unless signals and leg weights are volatility-standardized.
  - **Minimum 

```
        NNN
      
```

:** **```
        N≥20–30N \ge 20\text{–}30N≥20–30
      
```** for a standalone single-class L/S book (

```
        ≥5–7\ge 5\text{–}7≥5–7
      
```

 names per leg in top/bottom quartiles); **```
        N≥30–40N \ge 30\text{–}40N≥30–40
      
```** (representing 

```
        ≥15–20\ge 15\text{–}20≥15–20
      
```

 genuinely low-correlation risk bets) for a vol-normalized cross-asset pooled book.
  - **Smallest valid addition:** Add **~20–25 liquid ETFs** (e.g., 11 US sector SPDRs + major country/factor ETFs) or **~25 liquid USD-M crypto perps** (Binance/Bybit) to establish one clean 

```
        N≥30N \ge 30N≥30
      
```

 cross-section; across the 7 classes, stick to time-series signals or vol-normalized pooled rankings once 

```
        N≥30N \ge 30N≥30
      
```

.
- **Q4 — COMMODITY Dominance & Drawdown Significance:**

  - **Single statistical test:** **Paired stationary block bootstrap** (Politis–Romano random block length, mean 

```
        L≈20–63L \approx 20\text{–}63L≈20–63
      
```

 trading days, 

```
        B≥5,000B \ge 5{,}000B≥5,000
      
```

) on the paired daily returns 

```
        (rstrat,t,rhold,t)(r_{\text{strat}, t}, r_{\text{hold}, t})(rstrat,t​,rhold,t​)
      
```

 to compute a one-sided 

```
        ppp
      
```

-value and 95% CI for 

```
        ΔMDD=MDDstrat−MDDhold\Delta\text{MDD} = \text{MDD}_{\text{strat}} - \text{MDD}_{\text{hold}}ΔMDD=MDDstrat​−MDDhold​
      
```

 (preserving contemporaneous correlation and crisis vol-clustering; if "best config" was picked over 

```
        KKK
      
```

 trials, bootstrap 

```
        max⁡kΔMDDk\max_k \Delta\text{MDD}_kmaxk​ΔMDDk​
      
```

 / Hansen's SPA).
  - **One-sentence verdict:** "COMMODITY shows no return advantage over buy-and-hold (+5 bps/yr CAGR, paired daily 

```
        t=−0.34t = -0.34t=−0.34
      
```

), so the entire claim rests on a 14.8 pp shallower point-estimate max drawdown (-33.8% vs. -48.6%) that reflects only a few crisis episodes and cannot be treated as genuine risk dominance without a paired block-bootstrap CI corrected for config selection."
- **Q5 — Single Most Informative Next Analysis (Existing Data Only):**

  - **Run a matched-volatility static blend ablation:** For each asset class, construct the constant-weight portfolio 

```
        Rstatic,t=w~Rhold,t+(1−w~)rf,tR_{\text{static}, t} = \tilde{w} R_{\text{hold}, t} + (1 - \tilde{w}) r_{f, t}Rstatic,t​=w~Rhold,t​+(1−w~)rf,t​
      
```

 where 

```
        w~=σstrat/σhold\tilde{w} = \sigma_{\text{strat}} / \sigma_{\text{hold}}w~=σstrat​/σhold​
      
```

 matches the dynamic strategy's realized OOS volatility (and compare both against a parameter-free 20d/60d EWMA vol-scaler).
  - **Why:** Comparing a ~0.8x strategy to 1.0x buy-and-hold confounds **average de-leveraging (holding T-bills)** with **true timing skill**; matching realized volatility immediately reveals whether the frozen 2019 OLS vol model actually delivers higher CAGR/Sharpe and shallower block-bootstrapped drawdowns per unit of risk than holding a static cash-diluted benchmark with zero turnover costs.

- [1 cmegroup.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQEszY-kxC4CTBihPEN-Ai0zno4jiqo2nkeaXKOQjN9qKYK_g_0ykHOUyPnOxF8O7d-odvM22HrH_g-va0hgGJpDq8rIc9bG3K5-L_si7bAdJwiHSMN1IB_zrLwG8fhwLmhUIsU52ndOYBDJJmDgW7fso-l8IxWL4DI%3D)
- [2 eia.gov](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQH_0TVD4-_s8K-2M65oyYpCaEj1-HvwdBWtIdd9kKy78tpnxC_wMjaQd2d2uONz13N_WjvSdEnW5GKJJm5oURvJqG5WDQDSLmSbwAfNmHnfctfvuRuqAw2WHDSEurRK-ki2XTGcfwPKitNSbpe7mpwBRthS6AlBb28Kpnas6BrWt9vNOpBLDl38au875uLtQ-f5IBz01CijTycuPfJRfIhmxQ%3D%3D)
- [3 github.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQGfIMS0joRov4y6ydkOUC8R_s6V6569YxJr1njiIS9GFBfH0XW763bMAc4E1Es91Ixf-lXW7phcGKv2yqObZKblF1iWsuVx32K_fCCyb9aOYVQwtblh-nefTEF_Lb09jaSVfDHbx90A)
- [4 cboe.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQF-3xOqyUp0aTCMlgaNiHuKryxMePTC1EB4L2e9r6QoyVAlcfe37FjOxJAIfuRztTagijqHRu9py2fZRVYUagNz9riLibK-HkT2z1Io7lyUDDtlAxHX02d0fSzRbGbBj-RJB3I1R3cVDbzSzfIoxocKI3zXAU4ofRXcORfWWi_uQcDgXPfigeFrmCINrfRn71rI)
- [5 stackoverflow.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQHrjPwrcQtYpNPmd7C5V4iOCIwskjvC_Y1KlyjbOz1zoOdbOGTc8EEzORajsITERg4o_dReZqeH_frfst4-C9X9-Dmg82_sNCkHlxrYiL8_00n4BK1H-9uxWAvtxT90UjHIU_s1I_Dpo5o9mS4WmPJJ38OWSw7mTV1YC3jpZ7-d6Q%3D%3D)
- [6 youtube.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQEZEMjHWJpeaw3heoxFGed81Adlq9-0ei-_doaSzRQfVDccLpz7wTMq8uEuB2fCAlpOX0lxRLm26qOdd30X1-OEp9-3K-qJsVMILtU4ppOEUgHPk9ByGQ7Wn9_VTCpqEw%3D%3D)
- [7 usestring.ai](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQH5uuY3R4ZQ1ll0ik3aqA0PCJ9syyAmfGCpodXQlgN_Fj9uuuEnse3Y_oqoBmDN2gLSFMxaaxaKQWm4wsKWuyCfamSK6Sc72Gc7OfDKjye8Dm0E2xhhZc0dt3m8mJthVd2bxc9Ix9J6hK6U1HEY92A%3D)
- [8 cuni.cz](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQE9-CFeATw-E95q8XklMB4lEQDny5-gtkd_rrf-Di6FP5cdBP0vME1ZTLON_vg5xHRznHHKK0Xt02FKGN5-_qqdrKcaVNGGXFLYuiwPk4NIgUwdPcad8zIH3aS8bKb05piGBVB_Jwfzo2SuwUJPdNp4bvCHBVymS72Rl_ts5qGILtBWDYjIZy4PFIJXG2eokWAq5o2P7w%3D%3D)
- [9 github.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQHZVlUfsCQZEKbsjc9fchLt4Bkn0Eo_ua5PdVDVc2F8VCuCypYxu-O4KTFxYMW9pRMEk-Zg4dmJY7B4RuiMs-UGJyeGFDnaKrXhMNQ80_TjHNjib36Isrk7ZTnSzHF3Fv-E9WeKMX3X_2qCu4Wtt_f18x4gHIQ%3D)
- [10 medium.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQGmfprn7Ejp2lXCZZ0Pf0yEvI3g5xv7uLTduDJvLIsSFqcXNQqVu1yq8P4_tQ9oAe2taUAIpjwRIdLyveY9YMvWkfeKsfGm3RFsASHnnu_z3d91dHcsLDKjIDBISAGKisE8_3xs5_XFaJI6JYnitDF48phzRhCEYN9mbisTt-PsiVCN3g%3D%3D)
- [11 github.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQEK2XHD9_wcrumJ-W03Kc16nBzJOr6gee3aX4MAtXY-E8guC3nuIfj-_X7TYPrc506kJ6H6nP2SbhvcAVHBzHyArbctYAwTptwdiL1PJjiLQY8umby_H9S9Nd0ppg%3D%3D)
- [12 binance.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQFCCjQDJ228LSH7iPKr130mn-3eFjuPXa_CMAuYXpHYX-t-ZE-R-2Rx689fhr3qgSODaNTt4NmQ9Qxu3SV-I94Nw-UVOqYxGNZKKGao8zb34ldFgLxMfsASERwH0wBlj8QpahVhUmyhIqVa-4rU1nzjHYFW8KuUk3S6x-IKoXGnt7OMQMtKMOFzCKqJixcgE-bXYdoWeUMW3N8MC3EBBFcJ5RAIsq9PV9pjhgjw0Ys%3D)
- [13 github.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQE9T8gbhR1SzRkesfT4Xg2APr3pKwyx7ZGv1xZZ5PQyddzKpPLiNbkkmbEGUgCxo47sJAxMwRuBFcIriDueEZ7C2NvKv6yhQlaqLyoRhljvue30efgzH_MpaFEfDWB2PPMj_kDa90SSo40dYteQtS7hjxadqsgaE8bY-JtAjTc3HE1TnW-d30up95qWd9iKD8fc2eeW17zQFA%3D%3D)
- [14 binance.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQHBK4-AoWhRUJRYro0plG8TLYb8ShFq0aqakQvnEeAKhLxNTkQxbL6I3hW1ybDXy8S4rXpGMx-u_tsHl_sIGrz2y40BAh2EV_CAh8S_NctQ8Fedlp5mA-eaG8sjTHdXeyAzuAdm7DjQHUeZPJJlC0hT5g8SB8CrSW6crvZ7idnS)
- [15 github.io](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQHs49dHqZCcdCoAUqaNxBMdTqdYGEplA_XY0C_S1DSZ0z2pLIas0i6WycpHS5KT1hbAhpdPEgKSUkIGc7vAoqf7IJK0Wc0y4Nlv6a8zqIdCoaAaR3qqU0xb4X94VBSDyAtBPTj19OXa3qNCVro_QtLjoOo9QHN6ZQ%3D%3D)
- [16 github.io](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQG3RVFzcYnvtqxiiDRa4bw9QDNZ4CCwIAyfpDQYLhKNtoj0eW9aywvoUYn-2MchhCLjKMAPoFVOtxw8t5DnRMUFeAGxObZ-gU7d0mMBizyzFoy5uBXeP19BVUhuJcp-Rh_8QCb__ioJ4jA%3D)
- [17 gitlab.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQEG3TED0KP5C17J0I24FsykCMH0DuzMqnBTY7j6p5DoAwQmV72wHOoVbDnGtbb_DDl6E2aBh6TCXty6MWpNu-YiftRFVd-4fMbDuuyxVyD9EY4rmvSv5x9ChoAS)
- [18 treasury.gov](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQHQqnJUHPR2wsQIugaGS7VPFTeSKOn-h81kOBqVOBCayv8nAXXUhvFtCAo24D0vwYheT-ml2ZMzO1-m-5z383pBTc28QkuMhBCILKimS6l2v-PgbaZuyft91_ZBdF7hNPQcyUEmgJW5MUBcinQF81VmPZoHWh0%3D)
- [19 github.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQH32SWG3zPxrM-6iRHGeCoZayg4NKlYLPwOg6Y283-L_E7D6ZR4-wXY-4vTRzpUDhED5YunSkOuXgOzz7lCkUhAh5bW1NkSmvYkwgyJeFJQ87dnbCANBYc0cH2Dz21egSP2m9BfMWiTbU_0-w9Mk9qxvdgRQG24oiTL_JxocncJm1K7FLrsw6MWSUsrucgYJYN37jPY3h6ZWE0zH_-1-doLkejf7VS7CBY%3D)
- [20 microsoft.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQHg_MMCah4LWuaqesbB8p0ENmk3bm9068vMB3z6-8ux72RNHIwSRyGON0KC7fCz91lqOpsigQuzFSNCXNxf1RQPwpeJUVThcBLhgcGwrvUlcRo2IrXVz49JNysUbuuoHa4Wn1u2IgML-Uly9q-tnY-HctTQOK_uCnIH03Fe_yKQE5Dar7fIskgAuP5H66YnmaRUm-KyGotwTVx-)
- [21 econindx.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQFZiT1WXNHVl0D4aeb64iIJA2ZeHPKRJUGpfdF92TomBU_tuyXGFStL6qi6RJZ3o5y6x1ZvA0-2ZI7T-9RvY_nZolIk2pnJgFgw9SUj75c24AJQFSLn61FBQyr6o7BQMA-FADaxuPIYqT_4r_phFUAa)
- [22 federalreserve.gov](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQHXout50sTw60kwu8L7SSdkiC7B94q8Pd2bsdwK6RtaYGQCLpXeLwx15de0DvBUbEZ-EXg3bQeBwKNfsqV-BNS3CThT0MUUFYrr8K0yxvapvUVEUxViE1jfF7tw_F4hpq1eW9ssRUiqbgqeBDbAyUauPA%3D%3D)
- [23 pyatl.dev](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQFBsiRPhYYcfp0Vurpu1R4nilJGEwijlpXL4SLJJjmkduBqvg4MuoH3UwBLSOS_NBfk4Fn3sJPwaGKd75ajb2NtFvC09t9q7WQ_l9SjnDkLGrhCvzssIWRN0tF2C29jLhd2Fm8t_TA5YZI5AaqGPkvWaZb8VbsNG9AcP9s-XONKxFi7yAj_53O5)
- [24 fibric.io](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQFo94qsgKPrKgHHknCxs5oAGUeCi26QmEmCFWfri_bo8LvbzuigXkjvANds-fXNQPUyTKW_bOi1AgnGI-AGe-ErAMps1gylIBZbI5hLBq7708ati8ipQcKmNFk6pvduzu5jIu1FAtw%3D)
- [25 socrata.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQE_fP5x9FR6PP1lBhfhwJD823GBD3MXm-lsHi8aJimL8bfa3Icu6g1Q2zHKW20y9Xew54sni8UeWIir8dFjB8RXKTxgrCC_bX5Cp7J6txMyZ2EL2yDwBDOnrEnxCRsEhGTQf1qS6g%3D%3D)
- [26 socrata.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQEZ2IPryrhOavwl6zOTzrcGEXQRptGu9OIFCUeueM_AEKmhThTjbruiaJ64ZYui0RoBCJjcmC-NEe5EVj3GRJRz37ZnCew5R45yg11LNqN7niRtnQHpGXS1LI7RAyehit_5pYJI2UNRQgDBcbxzdIDfd_MHc0Kxt7DTt3eLAuiuclTO9C95yZZ9NGKyxfYM-M52Uj2b7y0_dwj1RQ%3D%3D)
- [27 socrata.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQE3Hq7To9ttuag6hXU17AQwgUGXn95jgcSzpHMMoSnWmH83W2oTLxvbVnQwBjaUwZGvt1UAPTNf1W8EqRJlsNzjWGRdH4Qz2akn5XVfCjqlNTZ103dj7hG1tjc3JP1CtdC4Jkhe1RZeHeUrr6U%3D)
- [28 socrata.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQGs0NBeWbtGW1IRkgYdGvVtEZHSF_5Rq26jAq1Zn_J_lLdxSD2wPtBrhejwapHrhMZ06ZUD0xd60xPrzg5SP5n8zjmkQk3Dq8csngcjFnUU5i8hWTRxfeBsFXwekmOmtw9Zqg%3D%3D)
- [29 github.com](https://www.google.com/url?sa=E&q=https%3A%2F%2Fvertexaisearch.cloud.google.com%2Fgrounding-api-redirect%2FAUZIYQGNNLaM36am1ac5Wts_xJzQinGmd0iWd3arhu9QPW-uEf27QoFsnqjpbVnIcX1-AqrLc9hr0aRTakLFcQYuH43XcAkFKw4VB-9AWtXNjGaXxF7vtQTQhqqn6a4VGUamTHkrzZSW8QCYXlbEyg%3D%3D)

- ["home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv"](https://www.google.com/search?q=%22home.treasury.gov%2Fresource-center%2Fdata-chart-center%2Finterest-rates%2Fdaily-treasury-rates.csv%22&client=app-vertex-grounding&safesearch=active)
- [socrata api rate limit anonymous app_token 1000 requests hour](https://www.google.com/search?q=socrata%20api%20rate%20limit%20anonymous%20app_token%201000%20requests%20hour&client=app-vertex-grounding&safesearch=active)
- [fred stlouisfed org graph fredgraph csv id rate limit](https://www.google.com/search?q=fred%20stlouisfed%20org%20graph%20fredgraph%20csv%20id%20rate%20limit&client=app-vertex-grounding&safesearch=active)
- ["cdn.cboe.com/data/us/futures/market_statistics/historical_data/VX" 2025 OR 2026](https://www.google.com/search?q=%22cdn.cboe.com%2Fdata%2Fus%2Ffutures%2Fmarket_statistics%2Fhistorical_data%2FVX%22%202025%20OR%202026&client=app-vertex-grounding&safesearch=active)
- [fred api rate limit 120 requests per minute](https://www.google.com/search?q=fred%20api%20rate%20limit%20120%20requests%20per%20minute&client=app-vertex-grounding&safesearch=active)
- [eia api v2 natural gas futures RNGC1 RNGC2](https://www.google.com/search?q=eia%20api%20v2%20natural%20gas%20futures%20RNGC1%20RNGC2&client=app-vertex-grounding&safesearch=active)
- [home treasury gov resource center data chart center interest rates csv xml](https://www.google.com/search?q=home%20treasury%20gov%20resource%20center%20data%20chart%20center%20interest%20rates%20csv%20xml&client=app-vertex-grounding&safesearch=active)
- [bybit v5 api rate limit market endpoints](https://www.google.com/search?q=bybit%20v5%20api%20rate%20limit%20market%20endpoints&client=app-vertex-grounding&safesearch=active)
- ["stooq.com/q/d/l/" apikey OR limit 2025 OR 2026](https://www.google.com/search?q=%22stooq.com%2Fq%2Fd%2Fl%2F%22%20apikey%20OR%20limit%202025%20OR%202026&client=app-vertex-grounding&safesearch=active)
- [cmegroup ftp settle stl csv free](https://www.google.com/search?q=cmegroup%20ftp%20settle%20stl%20csv%20free&client=app-vertex-grounding&safesearch=active)
- [home treasury gov daily-treasury-rates csv url pattern](https://www.google.com/search?q=home%20treasury%20gov%20daily-treasury-rates%20csv%20url%20pattern&client=app-vertex-grounding&safesearch=active)
- ["query1.finance.yahoo.com/v8/finance/chart" futures contract month](https://www.google.com/search?q=%22query1.finance.yahoo.com%2Fv8%2Ffinance%2Fchart%22%20futures%20contract%20month&client=app-vertex-grounding&safesearch=active)
- ["query1.finance.yahoo.com/v8/finance/chart" "NYM" OR "CME" OR "CBT" OR "CMX"](https://www.google.com/search?q=%22query1.finance.yahoo.com%2Fv8%2Ffinance%2Fchart%22%20%22NYM%22%20OR%20%22CME%22%20OR%20%22CBT%22%20OR%20%22CMX%22&client=app-vertex-grounding&safesearch=active)
- [publicreporting cftc gov resource socrata api cot endpoint](https://www.google.com/search?q=publicreporting%20cftc%20gov%20resource%20socrata%20api%20cot%20endpoint&client=app-vertex-grounding&safesearch=active)
- ["cdn.cboe.com/data/us/futures/market_statistics/historical_data"](https://www.google.com/search?q=%22cdn.cboe.com%2Fdata%2Fus%2Ffutures%2Fmarket_statistics%2Fhistorical_data%22&client=app-vertex-grounding&safesearch=active)
- [binance fapi v1 fundingRate limit rate limit](https://www.google.com/search?q=binance%20fapi%20v1%20fundingRate%20limit%20rate%20limit&client=app-vertex-grounding&safesearch=active)
- [bybit v5 market funding history endpoint limit](https://www.google.com/search?q=bybit%20v5%20market%20funding%20history%20endpoint%20limit&client=app-vertex-grounding&safesearch=active)

8:44 AM1m17.8s Google AI models may make mistakes, so double-check outputs.  Use Arrow Up and Arrow Down to select a turn, Enter to jump to it, and Escape to return to the chat. 

## Run settings

### Thinking level

High

Tools

Structured outputs

Code execution

Function calling

Grounding with Google Search

 Source:  Google Search 

### URL context

Advanced settings

Response ready.
 nonce=2994925fb721a6d6]