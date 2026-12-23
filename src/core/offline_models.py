"""Pacotes offline aceitos: endereço, SHA-256 e tamanho em bytes.

Fixados aqui para que um arquivo trocado no servidor nunca seja instalado.
"""

MODELS = {
    ("ar", "en"): (
        "https://argos-net.com/v1/translate-ar_en-1_0.argosmodel",
        "bc98cd4e27ca1cebfae9b7086b2ebc635e4dbed45e7cb5f0891cb7d22feacfad", 81869670),
    ("de", "en"): (
        "https://argos-net.com/v1/translate-de_en-1_3.argosmodel",
        "becc2b0011f8249fcb89be9ecb75ba0d876b1fab93c28ee6ff0420936897d637", 150512831),
    ("en", "ar"): (
        "https://argos-net.com/v1/translate-en_ar-1_0.argosmodel",
        "e2a6e84337f7ebbb55f9dc61dcba3a861c0d786ae5a46fa198fd8d6473f5c775", 88502631),
    ("en", "de"): (
        "https://argos-net.com/v1/translate-en_de-1_3.argosmodel",
        "6cd847f0c06c9c66013e6b0932e07fd54a6d90894659c02bf6c5247b72fb25b1", 150508297),
    ("en", "es"): (
        "https://argos-net.com/v1/translate-en_es-1_0.argosmodel",
        "d698d0ef87ad70d5d184b7fa6965905bf4368f09a2bb9ffb165a79bac96af0c4", 87503191),
    ("en", "fr"): (
        "https://argos-net.com/v1/translate-en_fr-1_9.argosmodel",
        "3a65ed83364f4e7b06e30f9dd823db1934899ed3ce839e63f46dc7b09dc797b4", 65472327),
    ("en", "hi"): (
        "https://argos-net.com/v1/translate-en_hi-1_1.argosmodel",
        "60470a003a9c7339db8c060ed8eafc7cf999ba90dfa5dceebd8d0a4f75f1d3f0", 106752178),
    ("en", "it"): (
        "https://argos-net.com/v1/translate-en_it-1_0.argosmodel",
        "dde2180001a47904ecbbd688a41e35db8a040e4fd5b52e4f29b4bb499516ab32", 87660780),
    ("en", "ja"): (
        "https://argos-net.com/v1/translate-en_ja-1_1.argosmodel",
        "16300cc4eaa85320520cabcf433b63d01be40ef6966251de72043a083408f716", 120470284),
    ("en", "ko"): (
        "https://argos-net.com/v1/translate-en_ko-1_1.argosmodel",
        "e03d8e65e6d44525ec5808c3409fcf8728c76c2c76925372b6d3dc3278de17fc", 120789009),
    ("en", "nl"): (
        "https://argos-net.com/v1/translate-en_nl-1_8.argosmodel",
        "91406f040619fb519e16af9c304709e9f3195297e626eec6924d62c7c981a33b", 71504559),
    ("en", "pt"): (
        "https://argos-net.com/v1/translate-en_pt-1_9.argosmodel",
        "0c5350a2fa5b923de1346edc0d42e08e38bab2e33cede3a0b9a48eb4281ad8a9", 66179184),
    ("en", "ru"): (
        "https://argos-net.com/v1/translate-en_ru-1_9.argosmodel",
        "591d743ae103752b88ffc38785c50421320f4eff93c8967e0d3d2e14d4e27811", 195746693),
    ("en", "tr"): (
        "https://argos-net.com/v1/translate-en_tr-1_5.argosmodel",
        "2d553a00880a0c21dea5b1c375535659e6bf18c9bf2ce9847c2a2fd2ff50316a", 124742526),
    ("en", "uk"): (
        "https://argos-net.com/v1/translate-en_uk-1_4.argosmodel",
        "037ebc690c0f7287bff01b09006f76707d7089134205a91ef3d823a3c73811e3", 119889246),
    ("en", "zh"): (
        "https://argos-net.com/v1/translate-en_zh-1_9.argosmodel",
        "433e7c4f034d87fbe2353161e05f18646d7999452f801a4e1f0378522b9850ab", 70743021),
    ("es", "pt"): (
        "https://argos-net.com/v1/translate-es_pt-1_0.argosmodel",
        "c772951dee3917f799b701bde0612331f54e1aa09d709dd057bee6b41bb04936", 67510435),
    ("fr", "en"): (
        "https://argos-net.com/v1/translate-fr_en-1_9.argosmodel",
        "3b3052fee6bb1e8e8e632a26a723eb2a2c7710dfe73ba61ffd9b83e85d4f14c1", 66585033),
    ("hi", "en"): (
        "https://argos-net.com/v1/translate-hi_en-1_1.argosmodel",
        "f99eadf297073c0f5a320df5d634ebb73e9ab0b819404edf7bd0a0daf6b1ce43", 102381771),
    ("it", "en"): (
        "https://argos-net.com/v1/translate-it_en-1_0.argosmodel",
        "d2dd23b8b702f612b8127f07c7a0391f5f2a8b93344e6ddc9dd93c81824e85cb", 87190224),
    ("ja", "en"): (
        "https://argos-net.com/v1/translate-ja_en-1_1.argosmodel",
        "623e3477959a815eb0a5ef53e09079ae8f1f9d3bbcd230473baf28c03fb83335", 117155716),
    ("ko", "en"): (
        "https://argos-net.com/v1/translate-ko_en-1_1.argosmodel",
        "6da8f3db6ca40f42b1875570a1c06856f6e17c7ef62845d85de217ba548c1471", 118852077),
    ("nl", "en"): (
        "https://argos-net.com/v1/translate-nl_en-1_8.argosmodel",
        "f49ac90c5812e0cb86a2858f4cfa61accec8709612728e6f805f0771c9a91e0e", 69944805),
    ("pl", "en"): (
        "https://argos-net.com/v1/translate-pl_en-1_9.argosmodel",
        "07eda9edbd6ae5121df7c1d7bd847030423269b8c5056f1c222495c4a81e1721", 71696499),
    ("pt", "en"): (
        "https://argos-net.com/v1/translate-pt_en-1_9.argosmodel",
        "ae76df6f650895c16f2b582065014fab496755ca846ecb19fae81d51f332a38e", 69447231),
    ("ru", "en"): (
        "https://argos-net.com/v1/translate-ru_en-1_9.argosmodel",
        "e9ba8bf722d10a4a4c39f74289d5938fd47eac08dbe4ed0afd22d89445a5c3ac", 156239112),
    ("tr", "en"): (
        "https://argos-net.com/v1/translate-tr_en-1_5.argosmodel",
        "15217905586561fac843efb5730aabff9a1534d5a9aa3f6ebcc0f9641394ac2d", 120561223),
    ("zh", "en"): (
        "https://argos-net.com/v1/translate-zh_en-1_9.argosmodel",
        "62e7af5a3a48b530e47b7b3e5c78c2de79073ecd815750d2bf3ab35b4a67da2d", 74481402),
}
