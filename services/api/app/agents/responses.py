from typing import Dict


def _reason_snippet(reason_code: str, lang: str) -> str:
    code = (reason_code or "").upper()
    mapping = {
        "en": {
            "CUSTOMER_NOT_REACHABLE": "we couldn't reach you at the door or by phone",
            "ADDRESS_ISSUE": "our rider couldn't locate your address",
            "FUTURE_DELIVERY_REQUESTED": "you asked for delivery at another time",
            "CUSTOMER_REFUSED": "the delivery wasn't accepted at the door",
            "COD_NOT_READY": "cash wasn't ready for this COD order",
        },
        "hi": {
            "CUSTOMER_NOT_REACHABLE": "हम आपसे फ़ोन या दरवाज़े पर संपर्क नहीं कर पाए",
            "ADDRESS_ISSUE": "हमारा राइडर आपका पता नहीं ढूँढ पाया",
            "FUTURE_DELIVERY_REQUESTED": "आपने बाद में डिलीवरी के लिए कहा था",
            "CUSTOMER_REFUSED": "दरवाज़े पर डिलीवरी स्वीकार नहीं की गई",
            "COD_NOT_READY": "कैश ऑन डिलीवरी के लिए नकद उपलब्ध नहीं था",
        },
        "hinglish": {
            "CUSTOMER_NOT_REACHABLE": "aap se phone ya door par contact nahi ho paya",
            "ADDRESS_ISSUE": "humare rider ko aapka address nahi mila",
            "FUTURE_DELIVERY_REQUESTED": "aapne baad mein delivery ke liye kaha tha",
            "CUSTOMER_REFUSED": "door par delivery accept nahi hui",
            "COD_NOT_READY": "COD order ke liye cash ready nahi tha",
        },
        "ta": {
            "CUSTOMER_NOT_REACHABLE": "தொலைபேசி அல்லது வீட்டில் உங்களை தொடர்பு கொள்ள முடியவில்லை",
            "ADDRESS_ISSUE": "உங்கள் முகவரியை டெலிவரி ஊழியரால் கண்டுபிடிக்க முடியவில்லை",
            "FUTURE_DELIVERY_REQUESTED": "பின்னர் டெலிவரி செய்ய நீங்கள் கேட்டிருந்தீர்கள்",
            "CUSTOMER_REFUSED": "டெலிவரி ஏற்கப்படவில்லை",
            "COD_NOT_READY": "பணம் செலுத்த ரொக்கம் தயாராக இல்லை",
        },
    }
    bucket = mapping.get(lang, mapping["en"])
    return bucket.get(code, bucket["CUSTOMER_NOT_REACHABLE"])


def opening_message(customer_name: str, brand: str, awb: str, reason_code: str, lang: str) -> str:
    reason_txt = _reason_snippet(reason_code, lang)
    templates: Dict[str, str] = {
        "en": f"Hi {customer_name}, we tried delivering your {brand} order ({awb}) today, but {reason_txt}. How would you like to proceed — schedule a re-attempt (morning/afternoon/evening), update the address, or switch to prepaid? Reply STOP to opt out.",
        "hi": f"नमस्ते {customer_name}, हमने आज आपका {brand} ऑर्डर ({awb}) डिलीवर करने की कोशिश की, लेकिन {reason_txt}। आप कैसे आगे बढ़ना चाहेंगे — नई डिलीवरी का समय चुनें (सुबह/दोपहर/शाम), पता सही करें, या ऑनलाइन भुगतान चुनें? बंद करने के लिए STOP लिखें।",
        "hinglish": f"Namaste {customer_name}, humne aaj aapka {brand} order ({awb}) deliver karne ki koshish ki, lekin {reason_txt}. Aap kaise proceed karna chahenge — naya delivery slot (subah/dopahar/shaam), address update, ya online payment? Opt-out ke liye STOP reply karein.",
        "ta": f"வணக்கம் {customer_name}, இன்று உங்கள் {brand} ஆர்டரை ({awb}) டெலிவரி செய்ய முயற்சித்தோம், ஆனால் {reason_txt}. மீண்டும் டெலிவரி நேரம் (காலை/மதியம்/மாலை), முகவரி திருத்தம், அல்லது ஆன்லைன் கட்டணம் — எதை விரும்புகிறீர்கள்? நிறுத்த STOP என அனுப்பவும்.",
    }
    return templates.get(lang, templates["en"])


def reminder_message(brand: str, awb: str, lang: str) -> str:
    templates: Dict[str, str] = {
        "en": f"Friendly reminder: please share how you'd like us to handle your {brand} order ({awb}) so we don't send it back. This is our only reminder. Reply STOP to opt out.",
        "hi": f"एक विनम्र अनुस्मारक: कृपया बताएँ कि आप अपने {brand} ऑर्डर ({awb}) के लिए क्या चाहते हैं ताकि हम इसे वापस न भेजें। यह हमारा एकमात्र अनुस्मारक है। बंद करने के लिए STOP लिखें।",
        "hinglish": f"Ek chhota reminder: please bata dijiye ki aap apne {brand} order ({awb}) ke liye kya chahte hain taaki hum ise wapas na bhejein. Yeh humara aakhiri reminder hai. Opt-out ke liye STOP reply karein.",
        "ta": f"நினைவூட்டல்: உங்கள் {brand} ஆர்டரை ({awb}) திருப்பி அனுப்பாமல் இருக்க, உங்கள் விருப்பத்தை தெரிவிக்கவும். இது எங்களின் ஒரே நினைவூட்டல். நிறுத்த STOP என அனுப்பவும்.",
    }
    return templates.get(lang, templates["en"])


def opt_out_message(lang: str) -> str:
    return {
        "en": "You have been opted out. We will not send any more automated messages about this shipment.",
        "hi": "आपको ऑप्ट-आउट कर दिया गया है। इस शिपमेंट के लिए अब कोई और स्वचालित संदेश नहीं भेजा जाएगा।",
        "hinglish": "Aapko opt-out kar diya gaya hai. Ab is shipment ke liye koi aur automated message nahi bheja jayega.",
        "ta": "நீங்கள் விலக்கப்பட்டுள்ளீர்கள். இந்த ஆர்டருக்கு இனி தானியங்கி செய்திகள் அனுப்பப்படாது.",
    }.get(lang, "You have been opted out. We will not send any more automated messages.")


def abuse_close_message(lang: str) -> str:
    return {
        "en": "I'm sorry for the frustration caused. I'll close this chat now — if you'd still like help with your shipment, our support desk can assist you.",
        "hi": "आपको हुई असुविधा के लिए क्षमा चाहते हैं। मैं यह चैट अभी समाप्त कर रहा हूँ — यदि आपको सहायता चाहिए तो हमारी सपोर्ट टीम उपलब्ध है।",
        "hinglish": "Aapko hui pareshani ke liye maafi chahte hain. Main yeh chat ab close kar raha hoon — agar aapko help chahiye to humari support team aapki madad kar sakti hai.",
        "ta": "ஏற்பட்ட சிரமத்திற்கு வருந்துகிறோம். இந்த உரையாடலை இப்போது முடிக்கிறேன் — மேலும் உதவி தேவைப்பட்டால் எங்கள் ஆதரவு குழு உதவும்.",
    }.get(lang, "I'm sorry for the frustration caused. Our support desk is available if you need help.")


def no_promise_message(lang: str) -> str:
    return {
        "en": "I can't offer discounts, refunds, or free delivery on this order. However, I can schedule a re-attempt at your preferred slot, update your address, or process a return if you'd prefer.",
        "hi": "मैं इस ऑर्डर पर कोई छूट, रिफंड या मुफ्त डिलीवरी का वादा नहीं कर सकता। लेकिन मैं आपकी पसंद के समय पर री-अटेम्प्ट शेड्यूल कर सकता हूँ, पता अपडेट कर सकता हूँ, या वापसी दर्ज कर सकता हूँ।",
        "hinglish": "Main is order par discount, refund ya free delivery promise nahi kar sakta. Lekin main aapke preferred slot par re-attempt schedule kar sakta hoon, address update kar sakta hoon, ya return process kar sakta hoon.",
        "ta": "இந்த ஆர்டருக்கு தள்ளுபடி, பணம் திரும்பப் பெறுதல் அல்லது இலவச டெலிவரி வழங்க இயலாது. ஆனால் உங்கள் விருப்பமான நேரத்தில் மீண்டும் டெலிவரி செய்யவோ, முகவரியை மாற்றவோ, அல்லது திருப்பி அனுப்பவோ உதவ முடியும்.",
    }.get(lang, "I cannot offer discounts or refunds, but I can schedule a re-attempt or return.")


def off_topic_redirect_message(awb: str, lang: str) -> str:
    return {
        "en": f"I can only help with your delivery ({awb}). Would you like to schedule a re-attempt, update your address, pay online, or cancel this shipment?",
        "hi": f"मैं केवल आपकी डिलीवरी ({awb}) में मदद कर सकता हूँ। क्या आप री-अटेम्प्ट शेड्यूल करना, पता बदलना, ऑनलाइन भुगतान करना, या ऑर्डर रद्द करना चाहेंगे?",
        "hinglish": f"Main sirf aapki delivery ({awb}) mein help kar sakta hoon. Kya aap re-attempt schedule karna, address update karna, online pay karna, ya cancel karna chahte hain?",
        "ta": f"நான் உங்கள் டெலிவரி ({awb}) குறித்து மட்டுமே உதவ முடியும். மீண்டும் டெலிவரி, முகவரி மாற்றம், ஆன்லைன் கட்டணம் அல்லது ரத்து — எது தேவை?",
    }.get(lang, f"I can only help with your delivery ({awb}).")


def confirm_reattempt_prompt(date_str: str, slot: str, lang: str) -> str:
    slot_map = {
        "hi": {"morning": "सुबह", "afternoon": "दोपहर", "evening": "शाम"},
        "hinglish": {"morning": "subah", "afternoon": "dopahar", "evening": "shaam"},
        "ta": {"morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை"},
    }
    slot_lbl = slot_map.get(lang, {}).get(slot, slot)
    return {
        "en": f"Just to confirm: should I schedule a re-attempt on {date_str} in the {slot_lbl} slot?",
        "hi": f"कृपया पुष्टि करें: क्या मैं {date_str} को {slot_lbl} के स्लॉट में री-अटेम्प्ट शेड्यूल कर दूँ?",
        "hinglish": f"Confirm kar dein: kya main {date_str} ko {slot_lbl} slot mein re-attempt schedule kar doon?",
        "ta": f"உறுதி செய்யவும்: {date_str} அன்று {slot_lbl} நேரத்தில் மீண்டும் டெலிவரி அமைக்கலாமா?",
    }.get(lang, f"Confirm re-attempt on {date_str} ({slot})?")


def reattempt_scheduled_message(awb: str, date_str: str, slot: str, lang: str) -> str:
    return {
        "en": f"Done! Your re-attempt for {awb} is confirmed and updated in our TMS for {date_str} ({slot}). Thank you!",
        "hi": f"हो गया! आपके ऑर्डर {awb} का री-अटेम्प्ट {date_str} ({slot}) के लिए हमारे TMS में पुष्टि हो गया है। धन्यवाद!",
        "hinglish": f"Done! Aapke order {awb} ka re-attempt {date_str} ({slot}) ke liye TMS mein confirm ho gaya hai. Shukriya!",
        "ta": f"முடிந்தது! உங்கள் ஆர்டர் {awb} மீண்டும் டெலிவரி {date_str} ({slot}) அன்று TMS-இல் உறுதி செய்யப்பட்டது. நன்றி!",
    }.get(lang, f"Re-attempt for {awb} confirmed for {date_str} ({slot}).")


def confirm_address_prompt(line1: str, landmark: str, city: str, pincode: str, lang: str) -> str:
    lm_part = f", Landmark: {landmark}" if landmark else ""
    return {
        "en": f"Pincode {pincode} is serviceable. Please confirm the updated address: {line1}{lm_part}, {city} - {pincode}.",
        "hi": f"पिनकोड {pincode} सेवा योग्य है। कृपया नए पते की पुष्टि करें: {line1}{lm_part}, {city} - {pincode}।",
        "hinglish": f"Pincode {pincode} serviceable hai. Please naya address confirm karein: {line1}{lm_part}, {city} - {pincode}.",
        "ta": f"பின்கோடு {pincode} சேவையில் உள்ளது. புதிய முகவரியை உறுதி செய்யவும்: {line1}{lm_part}, {city} - {pincode}.",
    }.get(lang, f"Please confirm updated address: {line1}{lm_part}, {city} - {pincode}.")


def address_updated_message(awb: str, pincode: str, lang: str) -> str:
    return {
        "en": f"Your address for {awb} (pincode {pincode}) has been updated and verified in our TMS. Thank you!",
        "hi": f"आपका पता {awb} (पिनकोड {pincode}) हमारे TMS में अपडेट और सत्यापित हो गया है। धन्यवाद!",
        "hinglish": f"Aapka address {awb} (pincode {pincode}) TMS mein update aur verify ho gaya hai. Shukriya!",
        "ta": f"உங்கள் முகவரி {awb} (பின்கோடு {pincode}) TMS-இல் புதுப்பிக்கப்பட்டு உறுதி செய்யப்பட்டது. நன்றி!",
    }.get(lang, f"Address for {awb} updated in TMS.")


def invalid_pincode_message(bad_pin: str, unserviceable: bool, lang: str) -> str:
    if unserviceable:
        return {
            "en": f"Pincode {bad_pin} is currently not serviceable by us. Please share a different serviceable 6-digit pincode, or reply HUMAN to reach our ops team.",
            "hi": f"पिनकोड {bad_pin} पर अभी हमारी सेवा उपलब्ध नहीं है। कृपया कोई अन्य सेवा योग्य 6-अंकीय पिनकोड साझा करें, या सहायता के लिए HUMAN लिखें।",
            "hinglish": f"Pincode {bad_pin} abhi serviceable nahi hai. Please koi doosra valid 6-digit pincode share karein, ya humari team ke liye HUMAN reply karein.",
            "ta": f"பின்கோடு {bad_pin} தற்போது சேவையில் இல்லை. வேறு 6 இலக்க பின்கோடை பகிரவும், அல்லது HUMAN என அனுப்பவும்.",
        }.get(lang, f"Pincode {bad_pin} is not serviceable.")
    return {
        "en": f"The pincode '{bad_pin}' looks invalid — Indian pincodes must be 6 digits. Please share the correct 6-digit pincode.",
        "hi": f"पिनकोड '{bad_pin}' अमान्य लग रहा है — भारतीय पिनकोड 6 अंकों का होना चाहिए। कृपया सही 6-अंकीय पिनकोड भेजें।",
        "hinglish": f"Pincode '{bad_pin}' galat lag raha hai — valid Indian pincode 6 digits ka hota hai. Please sahi 6-digit pincode batayein.",
        "ta": f"பின்கோடு '{bad_pin}' தவறாக உள்ளது — சரியான 6 இலக்க பின்கோடை அனுப்பவும்.",
    }.get(lang, f"Invalid pincode '{bad_pin}'. Please share a valid 6-digit pincode.")


def confirm_prepaid_prompt(cod_amount: float | None, lang: str) -> str:
    amt = f" (₹{int(cod_amount)})" if cod_amount else ""
    return {
        "en": f"You can switch this order{amt} to prepaid — our TMS will send you a secure payment link (no discounts apply, and please never share card details, CVV, UPI PIN, or OTP here). Should I switch it to prepaid?",
        "hi": f"आप इस ऑर्डर{amt} को प्रीपेड में बदल सकते हैं — हमारा TMS आपको सुरक्षित पेमेंट लिंक भेजेगा (कोई छूट नहीं है, और कृपया कार्ड, UPI PIN या OTP यहाँ साझा न करें)। क्या मैं इसे प्रीपेड कर दूँ?",
        "hinglish": f"Aap is order{amt} ko prepaid mein switch kar sakte hain — humara TMS aapko secure payment link bhejega (koi discount nahi hai, aur please card, UPI PIN ya OTP yahan share na karein). Kya main prepaid mein switch kar doon?",
        "ta": f"இந்த ஆர்டரை{amt} ஆன்லைன் கட்டணத்திற்கு மாற்றலாம் — TMS பாதுகாப்பான கட்டண இணைப்பை அனுப்பும் (தள்ளுபடி இல்லை; அட்டை, UPI PIN அல்லது OTP பகிர வேண்டாம்). மாற்றலாமா?",
    }.get(lang, "Should I switch this order to prepaid and send a payment link?")


def prepaid_confirmed_message(awb: str, lang: str) -> str:
    return {
        "en": f"Done! Order {awb} has been switched to prepaid in our TMS and a secure payment link will be sent to your registered contact. Never share OTP or UPI PIN with anyone.",
        "hi": f"हो गया! ऑर्डर {awb} हमारे TMS में प्रीपेड में बदल दिया गया है और भुगतान लिंक भेजा जाएगा। कृपया OTP या UPI PIN किसी से साझा न करें।",
        "hinglish": f"Done! Order {awb} TMS mein prepaid switch ho gaya hai aur payment link bhej diya jayega. Please OTP ya UPI PIN kisi se share na karein.",
        "ta": f"முடிந்தது! ஆர்டர் {awb} TMS-இல் ஆன்லைன் கட்டணத்திற்கு மாற்றப்பட்டது. கட்டண இணைப்பு அனுப்பப்படும். OTP/UPI PIN யாரிடமும் பகிர வேண்டாம்.",
    }.get(lang, f"Order {awb} switched to prepaid in TMS.")


def confirm_rto_prompt(is_not_ordered: bool, lang: str) -> str:
    if is_not_ordered:
        return {
            "en": "I'm sorry to hear you didn't recognize this order — sometimes a family member places it. Would you like me to cancel and mark it for return (RTO)?",
            "hi": "यदि आपको यह ऑर्डर याद नहीं है तो हो सकता है परिवार के किसी सदस्य ने किया हो। क्या आप इसे रद्द करके वापस (RTO) भेजवाना चाहते हैं?",
            "hinglish": "Agar aapko yeh order yaad nahi hai to kabhi-kabhi family member order kar dete hain. Kya main ise cancel karke return (RTO) mark kar doon?",
            "ta": "இந்த ஆர்டர் உங்களுக்கு தெரியவில்லையென்றால் குடும்பத்தினர் ஆர்டர் செய்திருக்கலாம். இதை ரத்து செய்து திருப்பி அனுப்ப (RTO) உறுதி செய்கிறீர்களா?",
        }.get(lang, "Confirm cancelling and marking this order for RTO?")
    return {
        "en": "Just to confirm: you'd like to refuse this shipment and have it returned to the sender (RTO)?",
        "hi": "कृपया पुष्टि करें: क्या आप इस शिपमेंट को रद्द करके वापस भेजना (RTO) चाहते हैं?",
        "hinglish": "Confirm kar dein: kya aap is shipment ko cancel karke wapas bhejna (RTO) chahte hain?",
        "ta": "உறுதி செய்யவும்: இந்த ஆர்டரை ரத்து செய்து திருப்பி அனுப்ப (RTO) வேண்டுமா?",
    }.get(lang, "Confirm marking this shipment for RTO?")


def rto_confirmed_message(awb: str, lang: str) -> str:
    return {
        "en": f"Understood. Order {awb} has been marked for return (RTO) in our TMS. Thank you for confirming.",
        "hi": f"समझ गए। ऑर्डर {awb} को हमारे TMS में वापसी (RTO) के लिए दर्ज कर दिया गया है। पुष्टि के लिए धन्यवाद।",
        "hinglish": f"Samajh gaye. Order {awb} ko TMS mein return (RTO) mark kar diya gaya hai. Confirm karne ke liye shukriya.",
        "ta": f"புரிந்தது. ஆர்டர் {awb} TMS-இல் திருப்பி அனுப்ப (RTO) குறிக்கப்பட்டது. நன்றி.",
    }.get(lang, f"Order {awb} marked for RTO in TMS.")


def payment_secret_warning(lang: str) -> str:
    return {
        "en": "For your safety, please do NOT share card numbers, CVV, UPI PINs, passwords, or OTPs here. We only send official payment links through our TMS.",
        "hi": "आपकी सुरक्षा के लिए कृपया यहाँ कार्ड नंबर, CVV, UPI PIN, पासवर्ड या OTP साझा न करें।",
        "hinglish": "Aapki safety ke liye please yahan card number, CVV, UPI PIN, password ya OTP share na karein.",
        "ta": "உங்கள் பாதுகாப்பிற்காக அட்டை எண், CVV, UPI PIN, OTP ஆகியவற்றை இங்கு பகிர வேண்டாம்.",
    }.get(lang, "Please never share card details, UPI PINs, or OTPs here.")
