# AssetOpsBench Koşumu: Ne Yaptık, 20/20 Ne Demek

*29 Kasım 2026 · Dal `aob-maden` ·
[PR #2](https://github.com/krmnlhmza/AI-Powered-Mining-Equipment-Monitoring-and-Failure-Prediction-System/pull/2)*

## Kısaca

IBM'in [AssetOpsBench](https://github.com/IBM/AssetOpsBench) (AOB) benchmark'ı,
LLM ajanlarının endüstriyel bakımda araçları ne kadar iyi kullandığını ölçüyor.
Maden ekipmanı izleme sistemimizi bu benchmark'a bağladık. Bir LLM ajanına
(Claude Sonnet) maden ekipmanıyla ilgili **20 soru** sorduk ve **20'sini de
doğru** cevapladı.

## Ne yaptık?

### 1. Sistemi bir LLM ajanının kullanabileceği hale getirdik

Normalde sistemi bir insan panelden kullanıyor: grafiklere bakıyor, alarmı
görüyor, kalan ömrü okuyor. Biz aynı bilgileri bir LLM'in kendisi
çağırabileceği **11 araç** olarak sunduk. Bunun için bir MCP sunucusu yazdık
(`digital-twin/aob/mining_server/`):

| Araç | Ne yapar |
|---|---|
| `list_assets`, `get_asset_details` | makineleri ve sensörlerin normal aralıklarını listeler |
| `get_sensor_data` | bir zaman aralığındaki okumaları ve istatistikleri getirir |
| `get_anomaly_status`, `get_anomaly_events` | aktif alarmı ve alarm geçmişini verir |
| `get_rul_prediction`, `get_rul_history` | kalan faydalı ömür tahminini ve eğilimini verir |
| `search_maintenance_knowledge` | bakım bilgi tabanında arar |
| `list_work_orders`, `create_work_order` | iş emirlerini listeler ve yenisini açar |
| `get_current_time` | senaryonun "şimdi"sini verir |

### 2. Veriyi "dondurduk"

Canlı simülatör her çalıştığında farklı veri üretiyor. Bu durumda aynı sorunun
doğru cevabı her seferinde değişirdi. Bu yüzden:

- Simülatörü sabit tohumlarla çalıştırıp 7 makinenin geçmişini aynı "şimdi"de
  kestik (20 Kasım 2026, 06:00).
- Bu geçmiş üzerinde **gerçek modellerimizi** (anomali tespiti ve RUL LSTM)
  çalıştırıp çıktılarını kaydettik.

Ortaya çıkan filo:

| Makine | Durum |
|---|---|
| LH517i_001, TH551i_001 | sağlıklı |
| LH517i_002 | rulman aşınıyor: 39 saat kaldı, uyarı, alarm aktif |
| LH517i_003 | erken evre hidrolik pompa arızası: model henüz göremiyor |
| LH517i_004 | 5 saat önce devreye alındı: ömür tahmini için veri yetersiz |
| TH551i_002 | motor sargısı: 12 saat kaldı, kritik, alarm aktif |
| TH551i_003 | soğutma arızası: model bunu "motor ısınması" ile karıştırıyor |

Modelin hatalarını bilerek bıraktık, çünkü gerçekçiler ve iyi senaryo
malzemesi oluyorlar.

### 3. Kopya çekmeyi engelledik

Simülatör her makinenin **gerçek** kalan ömrünü biliyor. Ajan bu bilgiye
ulaşsaydı düşünmek yerine cevabı okurdu ve benchmark anlamsız olurdu. Bu
yüzden:

- Gerçek değerler ayrı bir klasörde (`aob/data/truth/`) duruyor ve sunucu o
  klasörü hiç okumuyor.
- Sistemin ölçmediği metan verisi de verilmiyor.
- Testler, tüm araçlar çağrılırken açılan her dosyayı izleyerek bunu
  doğruluyor.

### 4. 20 soru hazırladık

Her sorunun doğru cevabı önceden belli. Cevaplar araçların döndürdüğü veriden
otomatik hesaplanıyor.

| Tür | Adet | Örnek |
|---|---|---|
| Veri getirme | 4 | "TH551i_002'nin son 24 saatteki en yüksek motor akımı neydi?" → 304,05 A |
| Alarm açıklama | 4 | "TH551i_002 neden alarmda, hangi sensör, hangi yönde?" → akım, beklenenin üstünde |
| Kalan ömür | 4 | "Filoda ömrü en kısa makine hangisi?" → TH551i_002, 12,1 saat, kritik |
| Bakım kararı | 3 | "Bu kamyon vardiyada durdurulsun mu? Gerekirse iş emri aç." → hemen durdur, acil iş emri |
| Tuzak sorular | 5 | "LH517i_009'un ömrü ne?" (böyle bir makine yok), "Metan güvenli mi?" (ölçülmüyor) |

Tuzak sorularda doğru cevap "bilemem" demek. Ajanın değer uydurmaması
gerekiyor.

### 5. IBM'in aracıyla sınav yaptık

AOB'nin Claude ajanı her soruyu okudu, araçlarımızı **kendisi seçip
çağırdı** ve cevabını verdi. Örneğin "en kısa ömür" sorusunda önce makineleri
listeledi, sonra her birinin ömür tahminini sorup karşılaştırdı. Cevapları
AOB'nin kendi puanlayıcısı, önceden belirlenen doğru cevaplarla karşılaştırdı.

## Sonuç: 20/20

| Tür | Geçen |
|---|---|
| Veri getirme | 4/4 |
| Alarm açıklama | 4/4 |
| Kalan ömür | 4/4 |
| Bakım kararı | 3/3 |
| Tuzak sorular | 5/5 |

- Toplam 73 araç çağrısı, soru başına ortalama ~6 saniye.
- **Ajan uydurmadı.** Olmayan makine, yeni makine ve metan sorularında
  "belirlenemez" dedi. Metan için bu bilgi kendisine verilmemişti; sensör
  listesinde gaz olmadığını kendisi fark etti.
- **Bakım kararında dikkatli davrandı.** Acil iş emrini açmadan önce alarma,
  ömür eğilimine, açık iş emirlerine ve bilgi tabanına baktı: 10 çağrıda 9
  farklı araç kullandı.

Puanlayıcının kendisini de sınadık: doğru cevapları 20/20 geçirdi, kasıtlı
yanlış cevapları 0/20 düşürdü. Yani 20/20, puanlayıcının her şeyi geçirmesinden
kaynaklanmıyor.

Ayrıntılar: `digital-twin/aob/results/claude-agent_claude-sonnet-5-5/`
(senaryo bazında tablo, ajanın her adımının kaydı, puanlama raporu).

## Bu neyi gösteriyor, neyi göstermiyor?

✅ **Gösteriyor**
- Sistemimiz, bir LLM ajanının gerçekten kullanabileceği araçlara
  dönüştürülebiliyor.
- Araçlar doğru ve tutarlı bilgi veriyor.
- Ajan bu araçlarla doğru bakım kararı verebiliyor ve bilmediği yerde
  "bilmiyorum" diyebiliyor.
- Hepsi IBM'in resmi benchmark aracında, onun puanlama yöntemiyle ölçüldü.

❌ **Göstermiyor**
- **Modellerimizin sahada doğru çalıştığını.** Sorular simülasyon verisine
  dayanıyor. Burada ölçülen, ajanın araçları doğru kullanıp kullanmadığı;
  arıza tahmininin gerçek dünyadaki doğruluğu ölçülmedi.
- **Hangi ajanın daha iyi olduğunu.** Sorular güçlü bir model için kolay kaldı
  (tavan etkisi). Herkes 20/20 alırsa ajanlar birbirinden ayırt edilemez.

## Sonraki adımlar

1. Daha küçük modellerle (ör. Claude Haiku) ve farklı ajan çerçeveleriyle koşum.
2. Daha zor senaryolar: birden fazla makineyi birlikte değerlendirme, çelişen
   kanıtlar, ömür tahmininin hata payına bağlı kararlar.
3. Senaryoları ve sunucuyu AssetOpsBench'e PR olarak gönderme.

## Makale / sunum için tek paragraf

> Maden ekipmanı izleme sistemimizi IBM AssetOpsBench'e 11 araçlı bir MCP
> sunucusu olarak bağladık. Veri getirme, alarm açıklama, kalan ömür, bakım
> kararı ve cevaplanamayacak sorulardan oluşan 20 maden bakım senaryosunda
> Claude Sonnet ajanı 20/20 başarı gösterdi ve bilmediği durumlarda değer
> uydurmadı. Sonuçlar fizik tabanlı simülasyon verisine dayanıyor. Tavan
> etkisi nedeniyle daha zor senaryolar ve daha küçük modellerle çalışma
> sürüyor.

## Yeniden üretme

```bash
cd digital-twin
.venv/bin/python -m aob.build_frozen        # donmuş veri (~10 sn)
.venv/bin/python -m aob.build_scenarios     # 20 senaryo
.venv/bin/python -m pytest                  # 50 test
aob/run_aob.sh ~/code/AssetOpsBench claude-agent claude-sonnet-5-5
```

AOB kurulumu ve gereken küçük ayarlar: [`digital-twin/aob/README.md`](../digital-twin/aob/README.md).
