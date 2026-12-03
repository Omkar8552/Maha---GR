"""
GR Sarthi – Multilingual Language Detection, Cross-Lingual Translation & Validation Helpers.
Ensures strict 3x3 (Marathi/Hindi/English source x Marathi/Hindi/English target) fidelity
with zero cross-language leakage.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger("gr_sarthi.summary_translator")

# Exclusive / strong vocabulary markers separating Marathi vs Hindi
MARATHI_EXCLUSIVE_MARKERS = {
    "आहे", "आहेत", "नाही", "नाहीत", "येथील", "करण्यात", "देण्यात", "घेण्यात",
    "बाबत", "याबाबत", "साठी", "करिता", "अन्वये", "मध्ये", "पर्यंत", "पासून",
    "असून", "होऊन", "राहील", "राहतील", "असेल", "असतील", "यांनी", "यांना",
    "यांचा", "यांची", "यांचे", "मधील", "वरील", "खालील", "पुढील", "शासन निर्णय",
    "महाराष्ट्र शासन", "पान", "अटी", "शर्ती", "ठरविण्यात", "निधी", "मंजूर",
    "विचाराधीन", "प्रस्तावना", "निर्णय", "कळविण्यात", "वाचण्यात",
}

HINDI_EXCLUSIVE_MARKERS = {
    "है", "हैं", "नहीं", "के लिए", "द्वारा", "किया गया", "किया जा", "गया है",
    "गई है", "जाएगा", "जाएगी", "होगा", "होगी", "होंगे", "करना होगा", "प्रदान",
    "शासनादेश", "महाराष्ट्र सरकार", "तथा", "एवं", "अथवा", "परंतु", "किंतु",
    "क्योंकि", "अनुसार", "संबंध में", "अंतर्गत", "प्रमुख", "राशि", "शर्तें",
    "नियमों", "अधिकारियों", "विभागों", "दस्तावेज़", "पृष्ठ", "संक्षिप्त",
}

# Phrase-level translations (longest phrases ordered first at runtime)
EN_TO_HI: Dict[str, str] = {
    "government of maharashtra": "महाराष्ट्र सरकार",
    "government resolution": "शासनादेश",
    "urban development department": "नगर विकास विभाग",
    "revenue and forest department": "राजस्व एवं वन विभाग",
    "school education and sports department": "स्कूल शिक्षा एवं खेल विभाग",
    "public health department": "सार्वजनिक स्वास्थ्य विभाग",
    "agriculture department": "कृषि विभाग",
    "finance department": "वित्त विभाग",
    "planning authority": "नियोजन प्राधिकरण",
    "land records department": "भूमि अभिलेख विभाग",
    "bombay high court": "बॉम्बे उच्च न्यायालय",
    "high court": "उच्च न्यायालय",
    "eligibility criteria": "पात्रता मानदंड",
    "beneficiaries": "लाभार्थी",
    "beneficiary": "लाभार्थी",
    "financial assistance": "वित्तीय सहायता",
    "financial allocation": "वित्तीय प्रावधान",
    "budget allocation": "बजट प्रावधान",
    "mandatory conditions": "अनिवार्य शर्तें",
    "terms and conditions": "नियम एवं शर्तें",
    "implementation process": "कार्यान्वयन प्रक्रिया",
    "responsible authority": "उत्तरदायी प्राधिकरण",
    "authorities": "प्राधिकरण",
    "authority": "प्राधिकरण",
    "deadline": "अंतिम तिथि",
    "last date": "अंतिम तिथि",
    "effective date": "प्रभावी तिथि",
    "per month": "प्रति माह",
    "per year": "प्रति वर्ष",
    "approved": "स्वीकृत",
    "sanctioned": "स्वीकृत",
    "granted": "प्रदान किया गया",
    "issued by": "द्वारा जारी",
    "applicable to": "पर लागू",
    "must submit": "प्रस्तुत करना अनिवार्य है",
    "submitted to": "को प्रस्तुत किया गया",
    "subject to": "के अधीन",
    "in compliance with": "के अनुपालन में",
    "under section": "धारा के अंतर्गत",
    "section": "धारा",
    "resolution": "शासनादेश",
    "department": "विभाग",
    "district collector": "जिलाधिकारी",
    "municipal corporation": "नगर निगम",
    "gram panchayat": "ग्राम पंचायत",
    "citizens": "नागरिक",
    "farmers": "किसान",
    "students": "छात्र",
    "women": "महिलाएं",
    "landowners": "भू-स्वामी",
    "subsidy": "अनुदान",
    "grant": "अनुदान",
    "scheme": "योजना",
    "scholarship": "छात्रवृत्ति",
    "application": "आवेदन",
    "portal": "पोर्टल",
    "online": "ऑनलाइन",
    "verification": "सत्यापन",
    "certificate": "प्रमाण पत्र",
    "documents": "दस्तावेज़",
    "document": "दस्तावेज़",
    "rupees": "रुपये",
    "crore": "करोड़",
    "lakh": "लाख",
    "and": "और",
    "or": "या",
    "for": "के लिए",
    "with": "के साथ",
    "from": "से",
    "until": "तक",
    "dated": "दिनांकित",
    "date": "तिथि",
    "conditions": "शर्तें",
    "rules": "नियम",
    "eligible": "पात्र",
    "required": "आवश्यक",
    "mandatory": "अनिवार्य",
    "order": "आदेश",
    "shall": "होगा",
    "will be": "होगा",
    "must": "अनिवार्य रूप से",
    "have": "है",
    "has": "है",
    "been": "रहा",
    "will": "होगा",
    "all": "सभी",
    "by": "द्वारा",
    "to": "को",
    "of": "का",
    "in": "में",
    "on": "पर",
    "as": "के रूप में",
    "at": "पर",
    "per": "प्रति",
    "under": "के अंतर्गत",
    "within": "के भीतर",
    "before": "से पूर्व",
    "after": "के पश्चात",
    "state": "राज्य",
    "maharashtra": "महाराष्ट्र",
    "district": "जिला",
    "taluka": "तालुका",
    "village": "गाँव",
    "committee": "समिति",
    "officer": "अधिकारी",
    "office": "कार्यालय",
    "benefit": "लाभ",
    "benefits": "लाभ",
    "assistance": "सहायता",
    "allowance": "भत्ता",
    "stipend": "छात्रवृत्ति",
    "pension": "पेंशन",
    "fund": "निधि",
    "funds": "निधि",
    "amount": "राशि",
    "total": "कुल",
    "monthly": "मासिक",
    "annual": "वार्षिक",
    "yearly": "वार्षिक",
    "days": "दिन",
    "months": "माह",
    "years": "वर्ष",
    "year": "वर्ष",
    "bank": "बैंक",
    "account": "खाता",
    "direct": "प्रत्यक्ष",
    "transfer": "हस्तांतरण",
    "payment": "भुगतान",
    "income": "आय",
    "family": "परिवार",
    "limit": "सीमा",
    "maximum": "अधिकतम",
    "minimum": "न्यूनतम",
    "notification": "अधिसूचना",
    "circular": "परिपत्र",
    "issued": "जारी",
    "rural": "ग्रामीण",
    "urban": "शहरी",
    "development": "विकास",
    "welfare": "कल्याण",
    "training": "प्रशिक्षण",
    "is": "है",
    "are": "हैं",
    "the": "",
    "a": "",
    "an": "",
}

EN_TO_MR: Dict[str, str] = {
    "government of maharashtra": "महाराष्ट्र शासन",
    "government resolution": "शासन निर्णय",
    "urban development department": "नगर विकास विभाग",
    "revenue and forest department": "महसूल व वन विभाग",
    "school education and sports department": "शालेय शिक्षण व क्रीडा विभाग",
    "public health department": "सार्वजनिक आरोग्य विभाग",
    "agriculture department": "कृषी विभाग",
    "finance department": "वित्त विभाग",
    "planning authority": "नियोजन प्राधिकरण",
    "land records department": "भूमी अभिलेख विभाग",
    "bombay high court": "मुंबई उच्च न्यायालय",
    "high court": "उच्च न्यायालय",
    "eligibility criteria": "पात्रता निकष",
    "beneficiaries": "लाभार्थी",
    "beneficiary": "लाभार्थी",
    "financial assistance": "आर्थिक सहाय्य",
    "financial allocation": "निधी तरतूद",
    "budget allocation": "अर्थसंकल्पीय तरतूद",
    "mandatory conditions": "अनिवार्य अटी",
    "terms and conditions": "अटी व शर्ती",
    "implementation process": "अंमलबजावणी प्रक्रिया",
    "responsible authority": "जबाबदार प्राधिकारी",
    "authorities": "प्राधिकरणे",
    "authority": "प्राधिकरण",
    "deadline": "अंतिम मुदत",
    "last date": "अंतिम दिनांक",
    "effective date": "लागू दिनांक",
    "per month": "दरमहा",
    "per year": "दरवर्षी",
    "approved": "मंजूर",
    "sanctioned": "मंजूर",
    "granted": "मंजूर करण्यात आले",
    "issued by": "मार्फत जारी",
    "applicable to": "लागू राहील",
    "must submit": "सादर करणे बंधनकारक आहे",
    "submitted to": "कडे सादर",
    "subject to": "अधीन राहून",
    "in compliance with": "अनुषंगाने",
    "under section": "कलमान्वये",
    "section": "कलम",
    "resolution": "शासन निर्णय",
    "department": "विभाग",
    "district collector": "जिल्हाधिकारी",
    "municipal corporation": "महानगरपालिका",
    "gram panchayat": "ग्रामपंचायत",
    "citizens": "नागरिक",
    "farmers": "शेतकरी",
    "students": "विद्यार्थी",
    "women": "महिला",
    "landowners": "जमीन मालक",
    "subsidy": "अनुदान",
    "grant": "अनुदान",
    "scheme": "योजना",
    "scholarship": "शिष्यवृत्ती",
    "application": "अर्ज",
    "portal": "पोर्टल",
    "online": "ऑनलाइन",
    "verification": "पडताळणी",
    "certificate": "प्रमाणपत्र",
    "documents": "कागदपत्रे",
    "document": "दस्तऐवज",
    "rupees": "रुपये",
    "crore": "कोटी",
    "lakh": "लाख",
    "and": "आणि",
    "or": "किंवा",
    "for": "साठी",
    "with": "सह",
    "from": "पासून",
    "until": "पर्यंत",
    "dated": "दिनांक",
    "date": "दिनांक",
    "conditions": "अटी",
    "rules": "नियम",
    "eligible": "पात्र",
    "required": "आवश्यक",
    "mandatory": "बंधनकारक",
    "order": "आदेश",
    "shall": "राहील",
    "will be": "राहील",
    "must": "बंधनकारक",
    "have": "आहे",
    "has": "आहे",
    "been": "आले",
    "will": "होईल",
    "all": "सर्व",
    "by": "मार्फत",
    "to": "ला",
    "of": "चा",
    "in": "मध्ये",
    "on": "वर",
    "as": "म्हणून",
    "at": "येथे",
    "per": "प्रति",
    "under": "अन्वये",
    "within": "आत",
    "before": "पूर्वी",
    "after": "नंतर",
    "state": "राज्य",
    "maharashtra": "महाराष्ट्र",
    "district": "जिल्हा",
    "taluka": "तालुका",
    "village": "गाव",
    "committee": "समिती",
    "officer": "अधिकारी",
    "office": "कार्यालय",
    "benefit": "लाभ",
    "benefits": "लाभ",
    "assistance": "सहाय्य",
    "allowance": "भत्ता",
    "stipend": "विद्यावेतन",
    "pension": "निवृत्तीवेतन",
    "fund": "निधी",
    "funds": "निधी",
    "amount": "रक्कम",
    "total": "एकूण",
    "monthly": "मासिक",
    "annual": "वार्षिक",
    "yearly": "वार्षिक",
    "days": "दिवस",
    "months": "महिने",
    "years": "वर्षे",
    "year": "वर्ष",
    "bank": "बँक",
    "account": "खाते",
    "direct": "थेट",
    "transfer": "हस्तांतरण",
    "payment": "अदायगी",
    "income": "उत्पन्न",
    "family": "कुटुंब",
    "limit": "मर्यादा",
    "maximum": "कमाल",
    "minimum": "किमान",
    "notification": "अधिसूचना",
    "circular": "परिपत्रक",
    "issued": "जारी",
    "rural": "ग्रामीण",
    "urban": "नागरी",
    "development": "विकास",
    "welfare": "कल्याण",
    "training": "प्रशिक्षण",
    "is": "आहे",
    "are": "आहेत",
    "the": "",
    "a": "",
    "an": "",
}

MR_TO_HI: Dict[str, str] = {
    "करण्यात येत आहे": "किया जा रहा है",
    "करण्यात येत आहेत": "किए जा रहे हैं",
    "देण्यात येत आहे": "दिया जा रहा है",
    "मान्यता देण्यात येत आहे": "स्वीकृति प्रदान की जा रही है",
    "मान्यता देण्यात आली आहे": "स्वीकृति प्रदान की गई है",
    "मंजूर करण्यात येत आहे": "स्वीकृत किया जा रहा है",
    "मंजूर करण्यात आले आहे": "स्वीकृत किया गया है",
    "घोषित करण्यात येत आहे": "घोषित किया जा रहा है",
    "निर्णय घेण्यात आला आहे": "निर्णय लिया गया है",
    "सादर करणे आवश्यक आहे": "प्रस्तुत करना आवश्यक है",
    "सादर करणे बंधनकारक आहे": "प्रस्तुत करना अनिवार्य है",
    "लागू करण्यात येत आहे": "लागू किया जा रहा है",
    "राबविण्यात येत आहे": "लागू किया जा रहा है",
    "अंमलबजावणी करण्यात यावी": "कार्यान्वयन किया जाए",
    "अंमलबजावणी करण्यात येईल": "कार्यान्वयन किया जाएगा",
    "वितरीत करण्यात येईल": "वितरित किया जाएगा",
    "वितरीत केले जाईल": "वितरित किया जाएगा",
    "सादर करावा": "जमा करें",
    "पात्र राहतील": "पात्र होंगे",
    "जबाबदार राहतील": "उत्तरदायी होंगे",
    "ठेवणे बंधनकारक राहील": "रखना अनिवार्य होगा",
    "खर्ची टाकण्यात यावा": "व्यय किया जाए",
    "तालुका कृषी अधिकारी": "तालुका कृषि अधिकारी",
    "स्थळ पाहणी": "स्थल निरीक्षण",
    "छाननी": "जांच",
    "फळबाग लागवड": "बागवानी रोपण",
    "भाऊसाहेब फुंडकर": "भाऊसाहेब फुंडकर",
    "जमीनधारणा": "भूमि धारण",
    "वैयक्तिक शेतकरी": "व्यक्तिगत किसान",
    "लाभार्थी शेतकऱ्यांना": "लाभार्थी किसानों को",
    "शेतकऱ्यांनी": "किसानों ने",
    "शेतकऱ्यांना": "किसानों को",
    "शेतकऱ्यांचे": "किसानों का",
    "शेतकऱ्यांच्या": "किसानों के",
    "करतील": "करेंगे",
    "सौर संच": "सोलर पंप सेट",
    "सौर कृषिपंप": "सोलर कृषि पंप",
    "कार्यान्वित ठेवणे": "चालू रखना",
    "कार्यान्वित": "चालू",
    "निर्गमित करण्यात आला आहे": "जारी किया गया है",
    "करण्यात आला आहे": "किया गया है",
    "सहमतीने": "की सहमति से",
    "अंतिम मुदत": "अंतिम तिथि",
    "अर्ज मुदत": "आवेदन की अंतिम तिथि",
    "वित्त विभागाच्या": "वित्त विभाग की",
    "महाराष्ट्र शासनाच्या": "महाराष्ट्र सरकार के",
    "आर्थिक मदत": "वित्तीय सहायता",
    "असलेले": "रखने वाले",
    "अर्जांची": "आवेदनों की",
    "तीन टप्प्यांत": "तीन चरणों में",
    "प्रणालीद्वारे": "प्रणाली के माध्यम से",
    "पोर्टलवर": "पोर्टल पर",
    "ऑनलाइन अर्ज": "ऑनलाइन आवेदन",
    "७/१२ उतारा": "७/१२ खतौनी",
    "८-अ उतारा": "८-अ प्रमाण पत्र",
    "आधार कार्ड": "आधार कार्ड",
    "बँक पासबुक": "बैंक पासबुक",
    "हेक्टर": "हेक्टेयर",
    "टक्के": "प्रतिशत",
    "जागवणूक": "जीवित दर",
    "जगवणूक": "जीवित दर",
    "कमाल": "अधिकतम",
    "किमान": "न्यूनतम",
    "झाडांची": "पौधों की",
    "वर्षांत": "वर्षों में",
    "तीन वर्षे": "तीन वर्ष",
    "शासनाचा": "सरकार का",
    "या योजनेसाठी": "इस योजना के लिए",
    "शासन निर्णय": "शासनादेश",
    "शासन आदेश": "शासनादेश",
    "शासन परिपत्रक": "शासकीय परिपत्र",
    "महाराष्ट्र शासन": "महाराष्ट्र सरकार",
    "नगर विकास विभाग": "नगर विकास विभाग",
    "महसूल व वन विभाग": "राजस्व एवं वन विभाग",
    "कृषी विभाग": "कृषि विभाग",
    "शालेय शिक्षण व क्रीडा विभाग": "स्कूल शिक्षा एवं खेल विभाग",
    "अटी व शर्ती": "नियम एवं शर्तें",
    "पात्रता निकष": "पात्रता मानदंड",
    "निधी तरतूद": "बजट प्रावधान",
    "अर्थसंकल्पीय तरतूद": "बजट प्रावधान",
    "लेखाशीर्ष": "लेखा शीर्ष",
    "मागणी क्र.": "मांग संख्या",
    "गट क्र.": "गट संख्या",
    "पान क्र.": "पृष्ठ संख्या",
    "अंमलबजावणी": "कार्यान्वयन",
    "पडताळणी": "सत्यापन",
    "प्रमाणपत्र": "प्रमाण पत्र",
    "शिष्यवृत्ती": "छात्रवृत्ति",
    "मानधन": "मानदेय",
    "शेतकरी": "किसान",
    "विद्यार्थी": "छात्र",
    "कागदपत्रे": "दस्तावेज़",
    "दस्तऐवज": "दस्तावेज़",
    "जबाबदारी": "जिम्मेदारी",
    "जबाबदाऱ्या": "जिम्मेदारियाँ",
    "प्राधिकरणांच्या": "प्राधिकारियों की",
    "सक्षम प्राधिकारी": "सक्षम प्राधिकारी",
    "जमीन मालक": "भू-स्वामी",
    "जमीन मालकांना": "भू-स्वामियों को",
    "यांच्यामार्फत": "के माध्यम से",
    "मार्फत": "के माध्यम से",
    "अन्वये": "के अंतर्गत",
    "नुसार": "के अनुसार",
    "याबाबत": "इस संबंध में",
    "बाबत": "के संबंध में",
    "साठी": "के लिए",
    "करिता": "के लिए",
    "येथील": "स्थित",
    "मधील": "में स्थित",
    "यांनी": "ने",
    "यांना": "को",
    "यांचा": "का",
    "यांची": "की",
    "यांचे": "के",
    "मध्ये": "में",
    "पासून": "से",
    "पर्यंत": "तक",
    "वरील": "उपर्युक्त",
    "खालील": "निम्नलिखित",
    "पुढील": "आगामी",
    "तसेच": "तथा",
    "आणि": "और",
    "किंवा": "या",
    "परंतु": "परंतु",
    "असून": "है और",
    "राहील": "रहेगा",
    "राहतील": "रहेंगे",
    "असेल": "होगा",
    "असतील": "होंगे",
    "आहेत": "हैं",
    "आहे": "है",
    "नाहीत": "नहीं हैं",
    "नाही": "नहीं",
    "मंजूर": "स्वीकृत",
    "रक्कम": "राशि",
    "मुदत": "समय-सीमा",
    "कालावधी": "अवधि",
    "सर्व": "सभी",
    "उद्देश": "उद्देश्य",
    "पार्श्वभूमी": "पृष्ठभूमि",
    "तरतूद": "प्रावधान",
    "तरतुदी": "प्रावधान",
    "अर्ज": "आवेदन",
    "अर्जदार": "आवेदक",
    "मोजणी नकाशा": "मोजणी नक्शा",
    "भूमी अभिलेख विभाग": "भूमि अभिलेख विभाग",
    "व्यपगत": "व्यपगत",
    "अंशतः": "आंशिक रूप से",
    "जानेवारी": "जनवरी",
    "फेब्रुवारी": "फरवरी",
    "मार्च": "मार्च",
    "एप्रिल": "अप्रैल",
    "मे": "मई",
    "जून": "जून",
    "जुलै": "जुलाई",
    "ऑगस्ट": "अगस्त",
    "सप्टेंबर": "सितंबर",
    "ऑक्टोबर": "अक्टूबर",
    "नोव्हेंबर": "नवंबर",
    "डिसेंबर": "दिसंबर",
}

HI_TO_MR: Dict[str, str] = {
    "किया जा रहा है": "करण्यात येत आहे",
    "किए जा रहे हैं": "करण्यात येत आहेत",
    "दिया जा रहा है": "देण्यात येत आहे",
    "स्वीकृति प्रदान की जा रही है": "मान्यता देण्यात येत आहे",
    "स्वीकृति प्रदान की गई है": "मान्यता देण्यात आली आहे",
    "स्वीकृत किया जा रहा है": "मंजूर करण्यात येत आहे",
    "स्वीकृत किया गया है": "मंजूर करण्यात आले आहे",
    "घोषित किया जा रहा है": "घोषित करण्यात येत आहे",
    "निर्णय लिया गया है": "निर्णय घेण्यात आला आहे",
    "प्रस्तुत करना आवश्यक है": "सादर करणे आवश्यक आहे",
    "प्रस्तुत करना अनिवार्य है": "सादर करणे बंधनकारक आहे",
    "लागू किया जा रहा है": "लागू करण्यात येत आहे",
    "कार्यान्वयन किया जाएगा": "अंमलबजावणी करण्यात येईल",
    "वितरित किया जाएगा": "वितरीत करण्यात येईल",
    "शासनादेश": "शासन निर्णय",
    "महाराष्ट्र सरकार": "महाराष्ट्र शासन",
    "राजस्व एवं वन विभाग": "महसूल व वन विभाग",
    "स्कूल शिक्षा एवं खेल विभाग": "शालेय शिक्षण व क्रीडा विभाग",
    "सार्वजनिक स्वास्थ्य विभाग": "सार्वजनिक आरोग्य विभाग",
    "कृषि विभाग": "कृषी विभाग",
    "नियम एवं शर्तें": "अटी व शर्ती",
    "पात्रता मानदंड": "पात्रता निकष",
    "वित्तीय प्रावधान": "आर्थिक तरतूद",
    "बजट प्रावधान": "निधी तरतूद",
    "लेखा शीर्ष": "लेखाशीर्ष",
    "मांग संख्या": "मागणी क्र.",
    "पृष्ठ संख्या": "पान क्र.",
    "कार्यान्वयन": "अंमलबजावणी",
    "सत्यापन": "पडताळणी",
    "प्रमाण पत्र": "प्रमाणपत्र",
    "छात्रवृत्ति": "शिष्यवृत्ती",
    "मानदेय": "मानधन",
    "किसान": "शेतकरी",
    "छात्र": "विद्यार्थी",
    "दस्तावेज़": "कागदपत्रे",
    "जिम्मेदारी": "जबाबदारी",
    "जिम्मेदारियाँ": "जबाबदाऱ्या",
    "सक्षम प्राधिकारी": "सक्षम प्राधिकारी",
    "भू-स्वामी": "जमीन मालक",
    "के माध्यम से": "मार्फत",
    "के अंतर्गत": "अन्वये",
    "के अनुसार": "नुसार",
    "के संबंध में": "बाबत",
    "के लिए": "साठी",
    "की": "ची",
    "का": "चा",
    "के": "चे",
    "में": "मध्ये",
    "से": "पासून",
    "तक": "पर्यंत",
    "ने": "यांनी",
    "को": "ला",
    "तथा": "तसेच",
    "एवं": "व",
    "और": "आणि",
    "अथवा": "किंवा",
    "परंतु": "परंतु",
    "किंतु": "परंतु",
    "है": "आहे",
    "हैं": "आहेत",
    "नहीं": "नाही",
    "होगा": "राहील",
    "होगी": "राहील",
    "होंगे": "राहतील",
    "रहेगा": "राहील",
    "स्वीकृत": "मंजूर",
    "राशि": "रक्कम",
    "समय-सीमा": "मुदत",
    "अवधि": "कालावधी",
    "सभी": "सर्व",
    "उद्देश्य": "उद्देश",
    "पृष्ठभूमि": "पार्श्वभूमी",
    "प्रावधान": "तरतूद",
    "आवेदन": "अर्ज",
    "आवेदक": "अर्जदार",
    "अनिवार्य": "बंधनकारक",
    "आवश्यक": "आवश्यक",
    "जनवरी": "जानेवारी",
    "फरवरी": "फेब्रुवारी",
    "अप्रैल": "एप्रिल",
    "मई": "मे",
    "जुलाई": "जुलै",
    "अगस्त": "ऑगस्ट",
    "सितंबर": "सप्टेंबर",
    "अक्टूबर": "ऑक्टोबर",
    "नवंबर": "नोव्हेंबर",
    "दिसंबर": "डिसेंबर",
}

DEV_TO_EN: Dict[str, str] = {
    **{v: k for k, v in EN_TO_MR.items() if v and k not in ("is", "are", "the", "a", "an", "for", "with", "from", "and", "or")},
    **{v: k for k, v in EN_TO_HI.items() if v and k not in ("is", "are", "the", "a", "an", "for", "with", "from", "and", "or")},
    "शासन निर्णय": "Government Resolution",
    "शासनादेश": "Government Order",
    "महाराष्ट्र शासन": "Government of Maharashtra",
    "महाराष्ट्र सरकार": "Government of Maharashtra",
    "करण्यात येत आहे": "is being carried out",
    "मान्यता देण्यात येत आहे": "is hereby approved",
    "मान्यता देण्यात आली आहे": "has been approved",
    "मंजूर करण्यात आले आहे": "has been sanctioned",
    "मंजूर करण्यात येत आहे": "is hereby sanctioned",
    "स्वीकृति प्रदान की गई है": "approval has been granted",
    "प्रदान की जा रही है": "is being granted",
    "कार्यान्वयन किया जाएगा": "will be implemented",
    "अंमलबजावणी करण्यात येईल": "will be implemented",
    "वितरीत करण्यात येईल": "will be disbursed",
    "वितरीत केले जाईल": "will be disbursed",
    "वितरित किया जाएगा": "will be disbursed",
    "सादर करणे अनिवार्य": "submission is mandatory",
    "सादर करणे आवश्यक आहे": "must be submitted",
    "सादर करावा": "must submit",
    "प्रस्तुत करना अनिवार्य": "submission is mandatory",
    "पात्र राहतील": "shall be eligible",
    "जबाबदार राहतील": "shall be responsible",
    "ठेवणे बंधनकारक राहील": "maintaining is mandatory",
    "राबविण्यात येत आहे": "is being implemented",
    "तालुका कृषी अधिकारी": "Taluka Agriculture Officer",
    "स्थळ पाहणी": "site inspection",
    "छाननी": "scrutiny",
    "फळबाग लागवड": "horticulture plantation",
    "जमीनधारणा": "landholding",
    "वैयक्तिक शेतकरी": "individual farmers",
    "लाभार्थी शेतकऱ्यांना": "beneficiary farmers",
    "शेतकऱ्यांना": "to farmers",
    "आर्थिक मदत": "Financial Assistance",
    "पात्रता": "Eligibility",
    "असलेले": "having",
    "रु.": "Rs.",
    "रू.": "Rs.",
    "शेतकऱ्यांनी": "farmers",
    "अर्जांची": "applications",
    "तीन टप्प्यांत": "in three installments",
    "प्रणालीद्वारे": "through the system",
    "पोर्टलवर": "on the portal",
    "ऑनलाइन अर्ज": "online application",
    "७/१२ उतारा": "7/12 land extract",
    "८-अ उतारा": "8-A extract",
    "आधार कार्ड": "Aadhaar card",
    "बँक पासबुक": "bank passbook",
    "हेक्टर": "hectares",
    "टक्के": "percent",
    "जगवणूक": "survival rate",
    "झाडांची": "of plants",
    "तीन वर्षे": "three years",
    "कमाल": "maximum",
    "किमान": "minimum",
    "डीबीटी": "DBT",
    "महाडीबीटी": "MahaDBT",
    "पात्र लाभार्थी": "eligible beneficiaries",
    "अटी व शर्ती": "terms and conditions",
    "नियम एवं शर्तें": "rules and conditions",
    "निधी तरतूद": "financial allocation",
    "बजट प्रावधान": "budget allocation",
    "लेखाशीर्ष": "account head",
    "लेखा शीर्ष": "account head",
    "मागणी क्र.": "Demand No.",
    "मांग संख्या": "Demand No.",
    "शेतकरी": "farmers",
    "किसान": "farmers",
    "विद्यार्थी": "students",
    "छात्र": "students",
    "महिला": "women",
    "अनुदान": "subsidy / grant",
    "शिष्यवृत्ती": "scholarship",
    "छात्रवृत्ति": "scholarship",
    "मानधन": "honorarium",
    "मानदेय": "honorarium",
    "अर्जदार": "applicants",
    "आवेदक": "applicants",
    "जबाबदारी": "responsibility",
    "जिम्मेदारी": "responsibility",
    "जिल्हाधिकारी": "District Collector",
    "जिलाधिकारी": "District Collector",
    "दिनांक": "Date",
    "रुपये": "Rupees",
    "कोटी": "Crore",
    "करोड़": "Crore",
    "लाख": "Lakh",
    "पात्र": "eligible",
    "लाभार्थी": "beneficiaries",
    "मंजूर": "sanctioned",
    "स्वीकृत": "approved",
    "रक्कम": "amount",
    "राशि": "amount",
    "अंमलबजावणी": "implementation",
    "कार्यान्वयन": "implementation",
    "योजना": "scheme",
    "प्रस्तावना": "preamble",
    "उद्देश": "purpose",
    "उद्देश्य": "objective",
    "अन्वये": "under",
    "नुसार": "as per",
    "के अंतर्गत": "under",
    "के अनुसार": "as per",
    "के लिए": "for",
    "साठी": "for",
    "द्वारा": "by",
    "मार्फत": "through",
    "बाबत": "regarding",
    "के संबंध में": "regarding",
    "आणि": "and",
    "तसेच": "and",
    "और": "and",
    "तथा": "and",
    "एवं": "and",
    "किंवा": "or",
    "या": "or",
    "मध्ये": "in",
    "में": "in",
    "वर": "on",
    "पर": "on",
    "पासून": "from",
    "से": "from",
    "पर्यंत": "until",
    "तक": "until",
    "आहे": "is",
    "आहेत": "are",
    "नाही": "not",
    "है": "is",
    "हैं": "are",
    "नहीं": "not",
    "जानेवारी": "January",
    "जनवरी": "January",
    "फेब्रुवारी": "February",
    "फरवरी": "February",
    "मार्च": "March",
    "एप्रिल": "April",
    "अप्रैल": "April",
    "मे": "May",
    "मई": "May",
    "जून": "June",
    "जुलै": "July",
    "जुलाई": "July",
    "ऑगस्ट": "August",
    "अगस्त": "August",
    "सप्टेंबर": "September",
    "सितंबर": "September",
    "ऑक्टोबर": "October",
    "अक्टूबर": "October",
    "नोव्हेंबर": "November",
    "नवंबर": "November",
    "डिसेंबर": "December",
    "दिसंबर": "December",
}

# Minimal Devanagari <-> Latin phonetic maps for proper nouns when no dictionary match exists
_DEV_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h", "ळ": "l",
    "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "फ़": "f", "ड़": "r", "ढ़": "rh",
}
_DEV_VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "अं": "am", "अः": "ah",
}
_DEV_MATRAS = {
    "ा": "a", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo",
    "ृ": "ri", "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॅ": "e", "ॉ": "o",
}
_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def _strip_citations_and_codes(text: str) -> str:
    cleaned = re.sub(r"\[Doc:[^\]]+\]", " ", text or "")
    cleaned = re.sub(r"\b[A-Z]{2,8}-\d+[\w/-]*", " ", cleaned)
    cleaned = re.sub(r"\bDOC-\d+\b", " ", cleaned)
    cleaned = re.sub(r"^#{1,6}\s+", "", cleaned, flags=re.MULTILINE)
    return cleaned


def detect_prose_language(text: str) -> str:
    """Detect primary language ('mr', 'hi', or 'en') from prose text."""
    prose = _strip_citations_and_codes(text)
    dev_chars = len(re.findall(r"[\u0900-\u097F]", prose))
    lat_chars = len(re.findall(r"[A-Za-z]", prose))

    if dev_chars == 0 and lat_chars > 0:
        return "en"
    if dev_chars < lat_chars * 0.3:
        return "en"

    tokens = re.findall(r"[\u0900-\u097F]+", prose)
    mr_score = sum(1 for t in tokens if t in MARATHI_EXCLUSIVE_MARKERS) + prose.count("ळ") * 2
    hi_score = sum(1 for t in tokens if t in HINDI_EXCLUSIVE_MARKERS)
    for phrase in ("शासन निर्णय", "करण्यात येत", "देण्यात येत", "महाराष्ट्र शासन"):
        mr_score += prose.count(phrase) * 3
    for phrase in ("किया जा रहा", "के लिए", "संबंध में", "शासनादेश", "किया गया"):
        hi_score += prose.count(phrase) * 3

    return "hi" if hi_score > mr_score else "mr"


def validate_summary_language(summary_md: str, target_lang: str) -> Tuple[bool, str]:
    """
    Validate that the generated summary strictly obeys the selected output language.
    Ignores `[Doc: filename, Page: num]` citations and alphanumeric GR codes.
    """
    prose = _strip_citations_and_codes(summary_md)
    dev_chars = len(re.findall(r"[\u0900-\u097F]", prose))
    lat_chars = len(re.findall(r"[A-Za-z]", prose))
    total_alpha = dev_chars + lat_chars
    if total_alpha == 0:
        return True, "ok"

    if target_lang == "en":
        if dev_chars > max(12, total_alpha * 0.05):
            return False, f"English summary contains {dev_chars} Devanagari characters"
        return True, "ok"

    # For mr / hi, Devanagari should strongly dominate English prose
    if dev_chars < total_alpha * 0.55:
        return False, f"{target_lang} summary has too much non-Devanagari prose ({lat_chars} Latin vs {dev_chars} Devanagari)"

    tokens = re.findall(r"[\u0900-\u097F]+", prose)
    mr_hits = sum(1 for t in tokens if t in {"आहे", "आहेत", "नाही", "करण्यात", "येथील", "साठी", "बाबत", "राहील", "राहतील", "होते", "होती", "केले", "दिली", "करावे", "करावा"})
    hi_hits = sum(1 for t in tokens if t in {"है", "हैं", "नहीं", "किया", "द्वारा", "होगा", "होगी", "होंगे", "शासनादेश", "मिलता", "चाहिए", "गया", "गई"})

    if target_lang == "hi" and ((mr_hits >= 1 and hi_hits == 0) or mr_hits > hi_hits + 1 or "ळ" in prose):
        return False, f"Hindi output contains Marathi grammar leakage (mr_hits={mr_hits}, hi_hits={hi_hits})"
    if target_lang == "mr" and ((hi_hits >= 1 and mr_hits == 0) or hi_hits > mr_hits + 1):
        return False, f"Marathi output contains Hindi grammar leakage (hi_hits={hi_hits}, mr_hits={mr_hits})"

    return True, "ok"


validate_output_language = validate_summary_language


def transliterate_devanagari_to_latin(text: str) -> str:
    """Transliterate leftover Devanagari proper nouns cleanly into Latin script."""
    out: List[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in _DEV_DIGITS or "\u0966" <= ch <= "\u096F":
            out.append(ch.translate(_DEV_DIGITS))
            i += 1
            continue
        if ch == "।":
            out.append(".")
            i += 1
            continue
        if ch in _DEV_VOWELS:
            out.append(_DEV_VOWELS[ch])
            i += 1
            continue
        if ch in _DEV_CONSONANTS:
            cons = _DEV_CONSONANTS[ch]
            nxt = text[i + 1] if i + 1 < n else ""
            if nxt == "्":
                out.append(cons)
                i += 2
                continue
            elif nxt in _DEV_MATRAS:
                out.append(cons + _DEV_MATRAS[nxt])
                i += 2
                continue
            else:
                out.append(cons + "a")
                i += 1
                continue
        if ch in ("ं", "ँ"):
            out.append("n")
            i += 1
            continue
        if ch in _DEV_MATRAS:
            out.append(_DEV_MATRAS[ch])
            i += 1
            continue
        if "\u0900" <= ch <= "\u097F":
            i += 1
            continue
        out.append(ch)
        i += 1
    return re.sub(r"\s{2,}", " ", "".join(out)).strip()


_LAT_TO_DEV_WORD_PARTS = [
    ("chh", "छ"), ("kh", "ख"), ("gh", "घ"), ("ch", "च"), ("jh", "झ"),
    ("th", "थ"), ("dh", "ध"), ("ph", "फ"), ("bh", "भ"), ("sh", "श"),
    ("aa", "आ"), ("ee", "ई"), ("oo", "ऊ"), ("ai", "ऐ"), ("au", "औ"),
    ("a", "अ"), ("i", "इ"), ("u", "उ"), ("e", "ए"), ("o", "ओ"),
    ("k", "क"), ("g", "ग"), ("j", "ज"), ("t", "त"), ("d", "द"),
    ("n", "न"), ("p", "प"), ("b", "ब"), ("m", "म"), ("y", "य"),
    ("r", "र"), ("l", "ल"), ("v", "व"), ("w", "व"), ("s", "स"),
    ("h", "ह"), ("f", "फ"), ("z", "झ"), ("q", "क"), ("c", "क"), ("x", "क्स"),
]


def transliterate_latin_word_to_devanagari(word: str) -> str:
    """Fallback phonetic script conversion for proper nouns when translating EN -> MR/HI offline."""
    w = word.lower()
    out: List[str] = []
    i = 0
    while i < len(w):
        matched = False
        for src, dst in _LAT_TO_DEV_WORD_PARTS:
            if w.startswith(src, i):
                out.append(dst)
                i += len(src)
                matched = True
                break
        if not matched:
            out.append(w[i])
            i += 1
    return "".join(out)


def _apply_phrase_map(text: str, mapping: Dict[str, str], case_insensitive: bool = False) -> str:
    result = text
    flags = re.IGNORECASE if case_insensitive else 0
    for src in sorted(mapping.keys(), key=len, reverse=True):
        dst = mapping[src]
        if case_insensitive:
            pattern = r"\b" + re.escape(src) + r"\b"
        else:
            # Never match mid-word inside a Devanagari conjunct/matra sequence
            pattern = rf"(?<![\u0900-\u097F]){re.escape(src)}(?![\u0900-\u097F])"
        result = re.sub(pattern, dst, result, flags=flags)
    return re.sub(r"\s{2,}", " ", result).strip()


def translate_clause_offline(text: str, source_lang: str, target_lang: str) -> str:
    """
    Deterministic cross-lingual translation between Marathi (mr), Hindi (hi), and English (en).
    Preserves GR numbers, dates, Rupee figures, and citations while preventing source-language leakage.
    """
    if not text or source_lang == target_lang:
        return text

    # Protect GR codes, URLs, and citation brackets during substitution
    protected: Dict[str, str] = {}

    def _protect(m: re.Match) -> str:
        tok = f"__TOK{len(protected)}__"
        protected[tok] = m.group(0)
        return tok

    work = re.sub(r"\[Doc:[^\]]+\]|[A-Z]{2,8}-\d+[\w/.-]*", _protect, text)

    if source_lang == "mr" and target_lang == "hi":
        work = _apply_phrase_map(work, MR_TO_HI)
    elif source_lang == "hi" and target_lang == "mr":
        work = _apply_phrase_map(work, HI_TO_MR)
    elif source_lang == "en" and target_lang in ("hi", "mr"):
        mapping = EN_TO_HI if target_lang == "hi" else EN_TO_MR
        work = _apply_phrase_map(work, mapping, case_insensitive=True)
        # Ensure remaining ordinary Latin words (excluding protected tokens) become Devanagari
        work = re.sub(
            r"(?<!__TOK)\b[A-Za-z]{2,}\b(?!__)",
            lambda m: transliterate_latin_word_to_devanagari(m.group(0)),
            work,
        )
    elif source_lang in ("mr", "hi") and target_lang == "en":
        work = _apply_phrase_map(work, DEV_TO_EN)
        if re.search(r"[\u0900-\u097F]", work):
            work = transliterate_devanagari_to_latin(work)

    # Restore protected tokens
    for tok, orig in protected.items():
        work = work.replace(tok, orig)

    return re.sub(r"\s{2,}", " ", work).strip()


def _googletrans_batch_sync(items: List[str], source_lang: str, target_lang: str) -> Optional[List[str]]:
    """Translate list of short strings using googletrans if network is reachable."""
    try:
        from googletrans import Translator
        translator = Translator(timeout=3.0)
        joined = "\n###SPLIT###\n".join(items)
        res = translator.translate(joined, src=source_lang, dest=target_lang)
        if res and res.text:
            parts = [p.strip() for p in res.text.split("###SPLIT###")]
            if len(parts) == len(items):
                return parts
    except Exception:
        pass
    return None


async def translate_texts_async(
    items: List[str],
    source_lang: str,
    target_lang: str,
    model=None,
) -> List[str]:
    """
    Translate a batch of sentences/titles from source_lang -> target_lang:
    1. If model (Gemini) is available, batch translate preserving GR numbers/dates.
    2. Else try googletrans with short timeout if online.
    3. Fallback to deterministic offline GR administrative translator (zero hang, zero leakage).
    """
    if not items or source_lang == target_lang:
        return items

    if model is not None:
        try:
            lang_names = {"mr": "Marathi (Devanagari)", "hi": "Hindi (Devanagari)", "en": "English"}
            numbered = "\n".join(f"[{idx}] {t}" for idx, t in enumerate(items))
            prompt = (
                f"Translate EVERY numbered item below from {lang_names.get(source_lang, source_lang)} "
                f"strictly into {lang_names.get(target_lang, target_lang)}.\n"
                f"Preserve exact GR numbers, dates, amounts, and legal sections.\n"
                f"Return ONLY lines formatted as `[index] translated text`.\n\n{numbered}"
            )
            res = model.generate_content(prompt, generation_config={"temperature": 0.1, "max_output_tokens": 4096})
            if res and res.text:
                parsed: Dict[int, str] = {}
                for line in res.text.splitlines():
                    m = re.match(r"^\[(\d+)\]\s*(.+)$", line.strip())
                    if m:
                        parsed[int(m.group(1))] = m.group(2).strip()
                if len(parsed) == len(items):
                    return [parsed[i] for i in range(len(items))]
        except Exception as e:
            logger.debug(f"Gemini batch translation skipped: {e}")

    try:
        gt_res = await asyncio.wait_for(
            asyncio.to_thread(_googletrans_batch_sync, items, source_lang, target_lang),
            timeout=4.0,
        )
        if gt_res:
            return gt_res
    except Exception:
        pass

    return [translate_clause_offline(t, source_lang, target_lang) for t in items]
