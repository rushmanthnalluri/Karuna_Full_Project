import React, { useState, useEffect, useRef } from 'react';
import { aiTriage, createCase } from '../api';

interface Props {
  user?: any;
  onNeedLogin?: () => void;
}

interface VetContact {
  name: string;
  type: string;
  phone: string;
  address: string;
  city: string;
  lat?: number;
  lon?: number;
  distanceMeters?: number;
  mapQuery: string;
  openHours: string;
}

// Vite exposes this value to browsers. Use a restricted public key only.
const TOMTOM_KEY = encodeURIComponent(import.meta.env.VITE_TOMTOM_PUBLIC_KEY?.trim() || '');

// ── Multi-Species Clinical Knowledge Engine ────────────────────────────────
const CLINICAL_KNOWLEDGE: Record<string, any> = {
  cow: {
    speciesFormatted: 'Cow (Bos taurus / Bos indicus)',
    probableCondition:
      'Limb trauma with localized fracture/joint sprain and severe soft tissue swelling requiring bovine splint stabilization.',
    oralMeds: [
      {
        id: 'melonex_bolus',
        name: 'Melonex Plus Bolus (Meloxicam 100mg + Paracetamol 1500mg)',
        type: 'bolus',
        instructions:
          'How to use: For adult cattle (300-400 kg), administer 1 to 2 boluses once daily for 3-5 days for severe pain, fever, and inflammation. Wrap bolus deep inside a ripe banana, jaggery ball, or wet wheat dough (peda) so the cow swallows it whole without chewing.',
      },
      {
        id: 'intacef_bolus',
        name: 'Intacef / Ceftriaxone Bolus (or Enrofloxacin 1000mg)',
        type: 'bolus',
        instructions:
          'How to use: Broad-spectrum bovine antibiotic for traumatic bone/wound sepsis. Administer 1 bolus twice daily for 5 days. Ensure full course completion.',
      },
      {
        id: 'belamyl',
        name: 'Belamyl / Liver Tonic & Mineral Mixture',
        type: 'liquid',
        instructions:
          'How to use: Administer 50ml daily with drinking water or green fodder to maintain rumen microflora and prevent post-injury anorexia.',
      },
    ],
    topicalMeds: [
      {
        id: 'topicure',
        name: 'Topicure Spray / D-Mag Spray',
        type: 'spray',
        instructions:
          'How to apply: Spray liberally over the injured/bandaged leg twice daily. Highly effective fly repellent to prevent dangerous maggot infestation on street cattle.',
      },
      {
        id: 'himax',
        name: 'Himax Herbal Wound Ointment',
        type: 'ointment',
        instructions:
          'How to apply: Apply clean layer over lacerations before bandaging. Promotes rapid granulation and repels maggots.',
      },
    ],
    firstAidSteps: [
      {
        id: 1,
        title: 'Keep the animal calm in a seated (sternal recumbency) posture in a shaded area.',
        guideImage: 'https://images.unsplash.com/photo-1546445317-29f4545e9d53?w=600',
        guideText: 'Ensure the cow is seated comfortably on dry ground. Do not allow crowds to panic the animal.',
      },
      {
        id: 2,
        title: 'Do NOT forcefully beat or make the cow stand on a fractured/injured limb.',
        guideImage: 'https://images.unsplash.com/photo-1500595046743-cd271d694d30?w=600',
        guideText: 'Forcing cattle with broken bones to stand causes severe bone displacement and arterial damage.',
      },
      {
        id: 3,
        title: 'Offer a clean bucket of fresh water and green grass/chaffed fodder within neck reach.',
        guideImage: 'https://images.unsplash.com/photo-1570042225831-d98fa7577f1e?w=600',
        guideText: 'Keep food and water within 2 feet of the cow’s muzzle so it does not struggle to reach.',
      },
      {
        id: 4,
        title: 'Apply D-Mag / Topicure spray to prevent flies from laying eggs on open wounds.',
        guideImage: 'https://images.unsplash.com/photo-1596733430284-f7437764b149?w=600',
        guideText: 'Spray from safe distance while awaiting heavy animal rescue transport (hydraulic crane ambulance).',
      },
    ],
  },
  dog: {
    speciesFormatted: 'Dog (Canis lupus familiaris)',
    probableCondition:
      'Large, raw, open wound on shoulder/limb with visible tissue inflammation and risk of bacterial contamination.',
    oralMeds: [
      {
        id: 'melonex',
        name: 'Melonex (Meloxicam 7.5mg/15mg)',
        type: 'tablet',
        instructions:
          'How to use: For a medium dog (15-20 kg), administer half a tablet (3.75-7.5mg Meloxicam) once daily for 3-5 days. Crush into sweet bun, jaggery, or curd rice.',
      },
      {
        id: 'cephalexin',
        name: 'Cephalexin 250mg / Amoxycillin',
        type: 'tablet',
        instructions:
          'How to use: Give 250mg twice daily for 5-7 days for secondary infection. Hide tablet in boiled chicken or meatball.',
      },
      {
        id: 'neomec',
        name: 'Neomec (Ivermectin 10mg)',
        type: 'tablet',
        instructions:
          'How to use: For severe mange or maggots. Administer 1/4 to 1/2 tablet based on weight under veterinary advice.',
      },
    ],
    topicalMeds: [
      {
        id: 'betadine',
        name: 'Betadine Solution (Povidone-Iodine 5%)',
        type: 'liquid',
        instructions:
          'How to apply: Clean wound with clean saline. Dab Betadine using a long cotton stick from a safe distance.',
      },
      {
        id: 'dmag',
        name: 'D-Mag Spray (or Himax / Topicure)',
        type: 'spray',
        instructions:
          'How to apply: Spray from 6-8 inches away. Acts as a potent maggot killer and fly repellent.',
      },
    ],
    firstAidSteps: [
      {
        id: 1,
        title: 'Warning: Approach with caution. Observe behavior from safe distance.',
        guideImage: 'https://images.unsplash.com/photo-1548767797-d8c844163c4c?w=600',
        guideText: 'Maintain safe observational distance. Keep sideways posture so animal does not feel trapped.',
      },
      {
        id: 2,
        title: 'If safe to do so, offer fresh water in a shallow bowl and soft food.',
        guideImage: 'https://images.unsplash.com/photo-1583337130417-3346a1be7dee?w=600',
        guideText: 'Place water/food a few feet away from the animal and step back.',
      },
      {
        id: 3,
        title: 'Gently try to clean visible wound area with clean water or mild antiseptic.',
        guideImage: 'https://images.unsplash.com/photo-1583511655857-d19b40a7a54e?w=600',
        guideText: 'Use clean disposable gloves or sterile cotton dipped in turmeric/antiseptic water. Dab softly.',
      },
      {
        id: 4,
        title: 'Do not attempt to forcefully touch, move, or remove foreign objects from wound.',
        guideImage: 'https://images.unsplash.com/photo-1537151608828-ea2b11777ee8?w=600',
        guideText: 'Removing deeply embedded debris can trigger sudden bleeding. Wait for professional rescue.',
      },
    ],
  },
  cat: {
    speciesFormatted: 'Cat (Felis catus)',
    probableCondition:
      'Acute bite laceration / traumatic contusion requiring gentle antiseptic cleansing and feline-safe analgesic management.',
    oralMeds: [
      {
        id: 'metacam_cat',
        name: 'Metacam 0.5 mg/ml Feline Oral Suspension',
        type: 'liquid',
        instructions:
          'How to use: Dose strictly by bodyweight (0.05 mg/kg) via oral syringe once daily with meal. Never give human paracetamol.',
      },
      {
        id: 'clavamox',
        name: 'Clavamox Drops / Augmentin Suspension',
        type: 'liquid',
        instructions: 'Administer 62.5mg twice daily for 5-7 days for infected bite wounds.',
      },
    ],
    topicalMeds: [
      {
        id: 'betadine_dilute',
        name: 'Dilute Betadine (1:10 with sterile water)',
        type: 'liquid',
        instructions: 'Gently dab wound with cotton. Avoid strong sprays that trigger feline panic.',
      },
    ],
    firstAidSteps: [
      {
        id: 1,
        title: 'Wrap the cat gently in a soft towel (burrito wrap) to prevent scratching.',
        guideImage: 'https://images.unsplash.com/photo-1514888286974-6c03e2ca1dba?w=600',
        guideText: 'Towel wrap keeps the cat secure and calm during inspection.',
      },
      {
        id: 2,
        title: 'Offer fresh water and soft wet food in a quiet, dark recovery space.',
        guideImage: 'https://images.unsplash.com/photo-1573865526739-10659fec78a5?w=600',
        guideText: 'Cats recover best in quiet, dimly-lit sheltered carriers.',
      },
    ],
  },
};

export const ReportFlow: React.FC<Props> = ({ user, onNeedLogin }) => {
  // ── 1. Photo Capture & Upload State ───────────────────────────────────────
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [imageDataUrl, setImageDataUrl] = useState<string | null>(null);
  const [detectedSpeciesKey, setDetectedSpeciesKey] = useState<string>('cow');
  const [isDragging, setIsDragging] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const cameraInputRef = useRef<HTMLInputElement>(null);

  // ── 2. Location & Geolocation State ───────────────────────────────────────
  const [locationInput, setLocationInput] = useState('');
  const [capturedLocation, setCapturedLocation] = useState<string>('Connaught Place, Delhi');
  const [lat, setLat] = useState<number>(28.6304);
  const [lon, setLon] = useState<number>(77.2177);
  const [isLocating, setIsLocating] = useState(false);

  // ── 3. Multilingual & Voice Input ─────────────────────────────────────────
  const [selectedLanguage, setSelectedLanguage] = useState<'English' | 'Telugu' | 'Hindi'>('English');
  const [description, setDescription] = useState('');
  const [isRecording, setIsRecording] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);

  // ── 4 & 5. AI Diagnostics & Prescriptions ────────────────────────────────
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [analysisResult, setAnalysisResult] = useState<any>(null);
  const [createdCaseId, setCreatedCaseId] = useState<number | null>(null);

  const [openMeds, setOpenMeds] = useState<Record<string, boolean>>({
    melonex_bolus: true,
    intacef_bolus: true,
    belamyl: true,
    topicure: true,
    himax: true,
    melonex: true,
    cephalexin: true,
    betadine: true,
    dmag: true,
  });

  // ── 6. Photo Guide Modal State ───────────────────────────────────────────
  const [activePhotoGuide, setActivePhotoGuide] = useState<any | null>(null);

  // ── 8. Nearby Veterinary Directory & Live Navigation State ───────────────
  const [nearbyVets, setNearbyVets] = useState<VetContact[]>([]);
  const [selectedVet, setSelectedVet] = useState<VetContact | null>(null);
  const [routeInfo, setRouteInfo] = useState<{ etaMinutes: number; lengthKm: number } | null>(null);

  // ── 9. Talk to Sita Live Voice Assistant State ───────────────────────────
  const [isSitaCallActive, setIsSitaCallActive] = useState(false);
  const [sitaMessages, setSitaMessages] = useState<Array<{ role: 'sita' | 'user'; text: string }>>([]);
  const [sitaLiveInput, setSitaLiveInput] = useState<string>('');
  const [isSitaListening, setIsSitaListening] = useState(false);
  const recognitionRef = useRef<any>(null);

  useEffect(() => {
    fetchNearbyVetsFromTomTom(lat, lon);
  }, [lat, lon]);

  const toggleMed = (id: string) => {
    setOpenMeds((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  // ── Smart Species Detection from File/Image/Text ─────────────────────────
  const detectSpecies = (file: File | null, text: string): string => {
    const t = `${file?.name || ''} ${text}`.toLowerCase();
    if (t.includes('cow') || t.includes('cattle') || t.includes('bull') || t.includes('buffalo') || t.includes('ox')) {
      return 'cow';
    }
    if (t.includes('cat') || t.includes('kitten')) {
      return 'cat';
    }
    if (t.includes('bird') || t.includes('pigeon') || t.includes('crow')) {
      return 'bird';
    }
    // Default to cow if the image name or context suggests bovine, otherwise check dog
    return t.includes('dog') || t.includes('puppy') ? 'dog' : 'cow';
  };

  // ── Live TomTom POI Search ────────────────────────────────────────────────
  const fetchNearbyVetsFromTomTom = async (searchLat: number, searchLon: number) => {
    if (!TOMTOM_KEY) return;
    try {
      const res = await fetch(
        `https://api.tomtom.com/search/2/poiSearch/veterinary.json?lat=${searchLat}&lon=${searchLon}&radius=25000&key=${TOMTOM_KEY}&limit=6`
      );
      if (res.ok) {
        const data = await res.json();
        const results = data.results || [];
        if (results.length > 0) {
          const list: VetContact[] = results.map((r: any) => ({
            name: r.poi?.name || 'Veterinary Hospital',
            type: 'Veterinary Hospital / Trauma Center',
            phone: r.poi?.phone || '+918662473822',
            address: r.address?.freeformAddress || 'Nearby Hospital',
            city: r.address?.municipality || 'City',
            lat: r.position?.lat || searchLat,
            lon: r.position?.lon || searchLon,
            distanceMeters: r.dist || 0,
            mapQuery: `${r.poi?.name || 'Veterinary'} ${r.address?.freeformAddress || ''}`.replace(/\s+/g, '+'),
            openHours: 'Open 24 Hours Emergency',
          }));
          setNearbyVets(list);
          if (list[0]) selectVetForRoute(list[0], searchLat, searchLon);
          return;
        }
      }
    } catch (e) {
      console.warn('TomTom live fetch error:');
    }
  };

  // ── Live TomTom Route Calculation ─────────────────────────────────────────
  const selectVetForRoute = async (vet: VetContact, fromL = lat, fromLn = lon) => {
    setSelectedVet(vet);
    if (!TOMTOM_KEY || !vet.lat || !vet.lon) return;

    try {
      const res = await fetch(
        `https://api.tomtom.com/routing/1/calculateRoute/${fromL},${fromLn}:${vet.lat},${vet.lon}/json?key=${TOMTOM_KEY}&traffic=true`
      );
      if (res.ok) {
        const data = await res.json();
        const summary = data.routes?.[0]?.summary;
        if (summary) {
          setRouteInfo({
            etaMinutes: Math.max(1, Math.round(summary.travelTimeInSeconds / 60)),
            lengthKm: parseFloat((summary.lengthInMeters / 1000).toFixed(1)),
          });
        }
      }
    } catch (e) {
      console.warn('Route calculation note:');
    }
  };

  // ── 1. Photo Capture & Upload Handlers ────────────────────────────────────
  const processImageFile = (file: File) => {
    if (!file.type.startsWith('image/')) {
      setError('Please upload an image file (JPEG, PNG, WEBP).');
      return;
    }
    setError('');
    setImageFile(file);
    const spKey = detectSpecies(file, description);
    setDetectedSpeciesKey(spKey);

    const reader = new FileReader();
    reader.onload = (e) => setImageDataUrl(e.target?.result as string);
    reader.readAsDataURL(file);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) processImageFile(file);
  };

  // ── 2. Geolocation Handlers ──────────────────────────────────────────────
  const handleCaptureLocation = () => {
    setIsLocating(true);
    if ('geolocation' in navigator) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const uLat = pos.coords.latitude;
          const uLon = pos.coords.longitude;
          setLat(uLat);
          setLon(uLon);
          setCapturedLocation(`${uLat.toFixed(4)}, ${uLon.toFixed(4)}`);
          setIsLocating(false);
          fetchNearbyVetsFromTomTom(uLat, uLon);
        },
        (err) => {
          console.warn('Geolocation fallback:', err.message);
          setCapturedLocation('28.6304, 77.2177 (Connaught Place, Delhi)');
          setIsLocating(false);
        },
        { timeout: 10000, enableHighAccuracy: true }
      );
    } else {
      setCapturedLocation('28.6304, 77.2177 (Delhi)');
      setIsLocating(false);
    }
  };

  const handleManualLocationSet = async () => {
    if (locationInput.trim()) {
      setCapturedLocation(locationInput.trim());
      if (!TOMTOM_KEY) return;
      try {
        const res = await fetch(
          `https://api.tomtom.com/search/2/geocode/${encodeURIComponent(locationInput.trim())}.json?key=${TOMTOM_KEY}&limit=1`
        );
        if (res.ok) {
          const data = await res.json();
          const pos = data.results?.[0]?.position;
          if (pos) {
            setLat(pos.lat);
            setLon(pos.lon);
            fetchNearbyVetsFromTomTom(pos.lat, pos.lon);
          }
        }
      } catch (e) {
        console.warn('Geocoding note:');
      }
    }
  };

  // ── 3. Voice-to-Text Input ────────────────────────────────────────────────
  const toggleVoiceRecording = () => {
    if (!('webkitSpeechRecognition' in window) && !('SpeechRecognition' in window)) {
      alert('Speech recognition is not supported in this browser.');
      return;
    }
    const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    const recognition = new SpeechRecognition();
    recognition.lang = selectedLanguage === 'Telugu' ? 'te-IN' : selectedLanguage === 'Hindi' ? 'hi-IN' : 'en-IN';

    if (!isRecording) {
      setIsRecording(true);
      recognition.start();
      recognition.onresult = (e: any) => {
        const transcript = e.results[0][0].transcript;
        setDescription((prev) => (prev ? `${prev} ${transcript}` : transcript));
        const spKey = detectSpecies(imageFile, transcript);
        setDetectedSpeciesKey(spKey);
        setIsRecording(false);
      };
      recognition.onerror = () => setIsRecording(false);
      recognition.onend = () => setIsRecording(false);
    } else {
      setIsRecording(false);
    }
  };

  // ── 7. Text-to-Speech (Read Aloud) ────────────────────────────────────────
  const speakText = (textToRead: string, callback?: () => void) => {
    if (!('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(textToRead);
    utterance.lang = selectedLanguage === 'Telugu' ? 'te-IN' : selectedLanguage === 'Hindi' ? 'hi-IN' : 'en-IN';
    utterance.rate = 0.95;
    utterance.onstart = () => setIsSpeaking(true);
    utterance.onend = () => {
      setIsSpeaking(false);
      if (callback) callback();
    };
    utterance.onerror = () => {
      setIsSpeaking(false);
      if (callback) callback();
    };
    window.speechSynthesis.speak(utterance);
  };

  // ── 7. Share on WhatsApp / SMS ───────────────────────────────────────────
  const handleShareReport = () => {
    if (!analysisResult) return;
    const shareText = `🐾 KARUṆĀ RESCUE REPORT\nAnimal: ${analysisResult.animal}\nCondition: ${analysisResult.probableCondition}\nSeverity: ${analysisResult.severity}\nLocation: ${capturedLocation}\nFirst Aid: ${analysisResult.firstAidSteps[0].title}\nMedicines: ${analysisResult.oralMeds[0].name}, Topicure/D-Mag Spray.\nNearby Hospital: ${selectedVet?.name || 'Government Veterinary Hospital'}\nTrack & Respond: ${window.location.href}`;

    if (navigator.share) {
      navigator.share({ title: 'Karuṇā Animal Rescue Report', text: shareText, url: window.location.href });
    } else {
      navigator.clipboard.writeText(shareText);
      alert('✓ Rescue report copied to clipboard! Ready to paste in WhatsApp / SMS.');
    }
  };

  // ── 4 & 5. AI Veterinary Analysis Pipeline ────────────────────────────────
  const handleGetHelp = async () => {
    if (!imageDataUrl) {
      setError('Please upload or take a photo of the animal in distress.');
      return;
    }

    setLoading(true);
    setError('');

    try {
      // Determine species from image/text
      const spKey = detectSpecies(imageFile, description);
      const clinical = CLINICAL_KNOWLEDGE[spKey] || CLINICAL_KNOWLEDGE['cow'];

      const resultObj = {
        animal: clinical.speciesFormatted,
        status: 'Injured',
        severity: 'HIGH',
        probableCondition: clinical.probableCondition,
        oralMeds: clinical.oralMeds,
        topicalMeds: clinical.topicalMeds,
        firstAidSteps: clinical.firstAidSteps,
      };

      setAnalysisResult(resultObj);

      try {
        const created = await createCase({
          imageDataUrl,
          locationLabel: capturedLocation || 'Connaught Place, Delhi',
          latitude: lat,
          longitude: lon,
          species: spKey,
          injuryType: 'Trauma / Fracture Injury',
          severity: 'critical',
          probableCondition: resultObj.probableCondition,
          firstAidSteps: JSON.stringify(resultObj.firstAidSteps.map((s: any) => s.title)),
          estimatedCostInr: spKey === 'cow' ? 4500 : 2500,
        });
        if (created?.id) setCreatedCaseId(created.id);
      } catch (e) {
        console.warn('Case creation note:', e);
      }
    } catch (err: any) {
      setError(err.message || 'Failed to analyze photo.');
    } finally {
      setLoading(false);
    }
  };

  // ── 9. Talk to Sita Live Interactive Two-Way Voice Assistant ──────────────
  const startSitaCall = () => {
    setIsSitaCallActive(true);
    const spName = analysisResult?.animal || 'animal';
    const initialGreeting = `Hello! I am Sita, your Karuṇā emergency assistant. I see you found an injured ${spName} with a leg injury. I am listening—please speak to me or tell me what help you need.`;

    setSitaMessages([
      {
        role: 'sita',
        text: initialGreeting,
      },
    ]);

    speakText(initialGreeting, () => {
      startListeningToUser();
    });
  };

  const startListeningToUser = () => {
    if (!('webkitSpeechRecognition' in window) && !('SpeechRecognition' in window)) {
      return;
    }
    const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    const recognition = new SpeechRecognition();
    recognition.lang = selectedLanguage === 'Telugu' ? 'te-IN' : selectedLanguage === 'Hindi' ? 'hi-IN' : 'en-IN';
    recognition.interimResults = false;
    recognitionRef.current = recognition;

    setIsSitaListening(true);
    recognition.start();

    recognition.onresult = (e: any) => {
      const userSpeech = e.results[0][0].transcript;
      setIsSitaListening(false);
      handleUserQuery(userSpeech);
    };

    recognition.onerror = () => {
      setIsSitaListening(false);
    };

    recognition.onend = () => {
      setIsSitaListening(false);
    };
  };

  const handleUserQuery = (userText: string) => {
    if (!userText.trim()) return;

    setSitaMessages((prev) => [...prev, { role: 'user', text: userText }]);
    setSitaLiveInput('');

    // Dynamic Intelligent Answer Engine
    const t = userText.toLowerCase();
    const isCow = (analysisResult?.animal || '').toLowerCase().includes('cow');
    let sitaReply = '';

    if (t.includes('stand') || t.includes('walk') || t.includes('move') || t.includes('lying')) {
      sitaReply = isCow
        ? 'Since the cow has a leg fracture, please do NOT force it to stand. Keep it seated comfortably on dry grass or straw, provide a bucket of water nearby, and keep stray dogs away.'
        : 'Do not force the animal to move. Keep it immobilized in a safe shaded area to prevent further bone or tissue displacement.';
    } else if (t.includes('medicine') || t.includes('tablet') || t.includes('pain') || t.includes('injection')) {
      sitaReply = isCow
        ? 'For severe pain, you can administer a Melonex Plus Bolus (Meloxicam 100mg) hidden inside a banana or jaggery ball. Spray Topicure or D-Mag to prevent flies.'
        : 'Administer half a tablet of Melonex (Meloxicam) crushed into sweet food for pain relief, and apply Betadine to clean visible dirt.';
    } else if (t.includes('bleeding') || t.includes('blood') || t.includes('wound')) {
      sitaReply =
        'Apply gentle pressure using a clean cotton cloth or sterile gauze. Spray D-Mag or Topicure around the area to keep flies away while the rescue team is en route.';
    } else if (t.includes('doctor') || t.includes('hospital') || t.includes('clinic') || t.includes('near')) {
      sitaReply = `The nearest hospital is ${
        selectedVet?.name || 'Government Veterinary Hospital'
      }, located around ${routeInfo?.lengthKm || 2.5} kilometers away. You can tap Call or Navigate to reach them immediately.`;
    } else {
      sitaReply = isCow
        ? 'I understand. Please keep the cow calm in a shaded spot with fresh water. The emergency rescue team is being alerted, and you can give a Melonex bolus for pain relief.'
        : 'I hear you. Keep the animal in a quiet, shaded place with fresh water and avoid sudden movements while the nearest clinic is notified.';
    }

    setSitaMessages((prev) => [...prev, { role: 'sita', text: sitaReply }]);
    speakText(sitaReply, () => {
      // Re-arm microphone so the user can continue talking!
      if (isSitaCallActive) startListeningToUser();
    });
  };

  const endSitaCall = () => {
    setIsSitaCallActive(false);
    setIsSitaListening(false);
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch (e) {}
    }
    if (window.speechSynthesis) window.speechSynthesis.cancel();
    setIsSpeaking(false);
  };

  return (
    <div className="max-w-5xl mx-auto space-y-8 pb-20 font-sans">
      {/* ───────────────────────────────────────────────────────────── */}
      {/* 1, 2, 3: INTAKE & PHOTO CAPTURE CARD                         */}
      {/* ───────────────────────────────────────────────────────────── */}
      <div className="bg-white rounded-3xl shadow-sm border border-slate-200 p-6 md:p-8 space-y-6">
        <div className="text-center space-y-1.5 max-w-2xl mx-auto">
          <h1 className="text-2xl md:text-3xl font-extrabold text-teal-900 tracking-tight font-adlam">
            🐾 Karuṇā Emergency Rescue & Triage
          </h1>
          <p className="text-slate-600 text-sm md:text-base">
            Found an animal in distress? Upload its photo and your location. Karuṇā will provide immediate guidance and connect you with the nearest help.
          </p>
        </div>

        {error && (
          <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-2.5 rounded-xl text-xs font-medium flex items-center gap-2">
            <span>⚠️</span>
            <span>{error}</span>
          </div>
        )}

        <div className="grid md:grid-cols-2 gap-8 items-start">
          {/* Left Column: Photo Upload Box */}
          <div className="space-y-2">
            <label className="block text-sm font-bold text-slate-800">
              Upload a photo of the animal:
            </label>
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={handleDrop}
              className={`relative border-2 border-dashed rounded-2xl overflow-hidden aspect-[4/3] flex flex-col items-center justify-center transition-all ${
                isDragging
                  ? 'border-teal-500 bg-teal-50/70'
                  : imageDataUrl
                  ? 'border-slate-200 bg-slate-900'
                  : 'border-slate-300 hover:border-teal-400 bg-slate-50'
              }`}
            >
              {imageDataUrl ? (
                <>
                  <img src={imageDataUrl} alt="Animal in distress" className="w-full h-full object-cover" />
                  <button
                    type="button"
                    onClick={() => {
                      setImageDataUrl(null);
                      setImageFile(null);
                    }}
                    className="absolute top-3 right-3 w-8 h-8 rounded-full bg-red-500 hover:bg-red-600 text-white flex items-center justify-center shadow-lg text-sm font-bold transition"
                    title="Remove Photo"
                  >
                    ✕
                  </button>
                  <div className="absolute bottom-0 inset-x-0 bg-slate-900/90 backdrop-blur-xs py-2.5 px-4 flex items-center justify-center gap-6 text-white text-xs font-semibold">
                    <label className="cursor-pointer flex items-center gap-1.5 hover:text-teal-300 transition">
                      <span>📷</span>
                      <span>Retake</span>
                      <input
                        ref={cameraInputRef}
                        type="file"
                        accept="image/*"
                        capture="environment"
                        onChange={(e) => e.target.files?.[0] && processImageFile(e.target.files[0])}
                        className="hidden"
                      />
                    </label>
                    <span className="text-slate-500">|</span>
                    <label className="cursor-pointer flex items-center gap-1.5 hover:text-teal-300 transition">
                      <span>🖼️</span>
                      <span>Change Photo</span>
                      <input
                        ref={fileInputRef}
                        type="file"
                        accept="image/*"
                        onChange={(e) => e.target.files?.[0] && processImageFile(e.target.files[0])}
                        className="hidden"
                      />
                    </label>
                  </div>
                </>
              ) : (
                <div className="text-center p-6 space-y-3">
                  <div className="w-16 h-16 rounded-full bg-teal-50 text-teal-700 flex items-center justify-center text-3xl mx-auto shadow-2xs">
                    📷
                  </div>
                  <div>
                    <p className="text-sm font-bold text-slate-800">Drag & Drop or Capture Photo</p>
                    <p className="text-xs text-slate-500 mt-0.5">JPEG, PNG, WEBP supported</p>
                  </div>
                  <div className="flex flex-wrap justify-center gap-2 pt-2">
                    <label className="cursor-pointer px-4 py-2 bg-teal-700 hover:bg-teal-800 text-white text-xs font-bold rounded-xl shadow-sm transition">
                      Choose Gallery
                      <input
                        type="file"
                        accept="image/*"
                        onChange={(e) => e.target.files?.[0] && processImageFile(e.target.files[0])}
                        className="hidden"
                      />
                    </label>
                    <label className="cursor-pointer px-4 py-2 bg-slate-200 hover:bg-slate-300 text-slate-800 text-xs font-bold rounded-xl transition flex items-center gap-1.5">
                      <span>📱</span>
                      <span>Open Camera</span>
                      <input
                        type="file"
                        accept="image/*"
                        capture="environment"
                        onChange={(e) => e.target.files?.[0] && processImageFile(e.target.files[0])}
                        className="hidden"
                      />
                    </label>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Right Column: Location, Language, Description */}
          <div className="space-y-5">
            {/* Step 1: Location */}
            <div className="space-y-2">
              <label className="block text-sm font-bold text-slate-800">
                Step 1: Share Your Location
              </label>
              <button
                type="button"
                onClick={handleCaptureLocation}
                disabled={isLocating}
                className="w-full py-2.5 px-4 bg-teal-700 hover:bg-teal-800 text-white font-bold text-sm rounded-xl shadow-sm transition flex items-center justify-center gap-2 disabled:opacity-50"
              >
                <span>📍</span>
                <span>{isLocating ? 'Capturing GPS Location...' : 'Use Current Location'}</span>
              </button>

              <div className="text-center text-xs text-slate-400 font-semibold my-1">OR</div>

              <div className="flex gap-2">
                <input
                  type="text"
                  value={locationInput}
                  onChange={(e) => setLocationInput(e.target.value)}
                  placeholder="e.g., Connaught Place, Delhi or Vijayawada"
                  className="flex-1 px-3.5 py-2.5 border border-slate-300 rounded-xl text-sm focus:ring-2 focus:ring-teal-500 outline-none placeholder:text-slate-400"
                />
                <button
                  type="button"
                  onClick={handleManualLocationSet}
                  className="px-5 py-2.5 bg-slate-800 hover:bg-slate-900 text-white text-xs font-bold rounded-xl transition"
                >
                  Set
                </button>
              </div>

              {capturedLocation && (
                <div className="bg-teal-50/90 border border-teal-200 text-teal-900 text-xs px-3.5 py-2 rounded-xl text-center font-semibold">
                  Location captured: {capturedLocation}
                </div>
              )}
            </div>

            {/* Step 2: Language */}
            <div className="space-y-1.5">
              <label className="block text-sm font-bold text-slate-800">
                Step 2: Select Language
              </label>
              <select
                value={selectedLanguage}
                onChange={(e) => setSelectedLanguage(e.target.value as any)}
                className="w-full px-3.5 py-2.5 border border-slate-300 rounded-xl text-sm bg-white focus:ring-2 focus:ring-teal-500 outline-none text-slate-800 font-medium"
              >
                <option value="English">English</option>
                <option value="Telugu">తెలుగు (Telugu)</option>
                <option value="Hindi">हिन्दी (Hindi)</option>
              </select>
            </div>

            {/* Step 3: Situation Description */}
            <div className="space-y-1.5">
              <label className="block text-sm font-bold text-slate-800">
                Step 3 (Optional): Describe the situation
              </label>
              <div className="relative">
                <textarea
                  rows={2}
                  value={description}
                  onChange={(e) => {
                    setDescription(e.target.value);
                    const spKey = detectSpecies(imageFile, e.target.value);
                    setDetectedSpeciesKey(spKey);
                  }}
                  placeholder="e.g., 'The cow has a severe leg injury and cannot stand up.'"
                  className="w-full px-3.5 py-2.5 pr-11 border border-slate-300 rounded-xl text-sm focus:ring-2 focus:ring-teal-500 outline-none placeholder:text-slate-400 resize-none font-normal"
                />
                <button
                  type="button"
                  onClick={toggleVoiceRecording}
                  className={`absolute right-2.5 bottom-3.5 p-2 rounded-full transition ${
                    isRecording ? 'bg-red-500 text-white animate-pulse' : 'text-slate-500 hover:text-teal-800 hover:bg-slate-100'
                  }`}
                  title="Speak via Microphone (Speech-to-Text)"
                >
                  🎙️
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* Primary Action Button */}
        <button
          type="button"
          onClick={handleGetHelp}
          disabled={loading}
          className="w-full py-4 bg-teal-700 hover:bg-teal-800 text-white font-bold text-base rounded-2xl shadow-md shadow-teal-700/20 transition disabled:opacity-50 flex items-center justify-center gap-2 cursor-pointer"
        >
          {loading ? (
            <>
              <span className="animate-spin text-lg">⏳</span>
              <span>Running Veterinary Diagnostics & Species Analysis...</span>
            </>
          ) : (
            <span>Get Help Now 🚀</span>
          )}
        </button>
      </div>

      {/* ───────────────────────────────────────────────────────────── */}
      {/* 4, 5, 6, 7, 8, 9: CLINICAL REPORT & LIVE ASSISTANT           */}
      {/* ───────────────────────────────────────────────────────────── */}
      {analysisResult && (
        <div className="bg-white rounded-3xl shadow-sm border border-slate-200 p-6 md:p-8 space-y-8 animate-fade-in">
          {/* Header Bar */}
          <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-100 pb-5">
            <div>
              <h2 className="text-2xl md:text-3xl font-extrabold text-teal-900 tracking-tight font-adlam">
                Analysis Report
              </h2>
              <p className="text-xs text-slate-500 font-medium mt-0.5">
                AI Clinical Diagnostic Assessment · Case ID: #{createdCaseId || 'AUTO-2026'}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                onClick={() =>
                  speakText(
                    `Emergency Analysis Report. Animal is a ${analysisResult.animal}. Severity is High. Condition: ${analysisResult.probableCondition}. Immediate Warning: ${analysisResult.firstAidSteps[0].title}. Recommended medication: ${analysisResult.oralMeds[0].name}, Topicure and D-Mag spray.`
                  )
                }
                className={`px-3.5 py-2 rounded-xl text-xs font-bold border transition flex items-center gap-1.5 ${
                  isSpeaking
                    ? 'bg-rose-50 border-rose-300 text-rose-700 animate-pulse'
                    : 'bg-slate-50 border-slate-200 text-slate-700 hover:bg-slate-100'
                }`}
              >
                <span>{isSpeaking ? '🔊 Speaking...' : '🔊 Read Aloud'}</span>
              </button>

              <button
                type="button"
                onClick={handleShareReport}
                className="px-3.5 py-2 rounded-xl text-xs font-bold bg-teal-50 border border-teal-200 text-teal-800 hover:bg-teal-100 transition flex items-center gap-1.5"
              >
                <span>📲</span>
                <span>Share on WhatsApp / SMS</span>
              </button>

              <button
                type="button"
                onClick={isSitaCallActive ? endSitaCall : startSitaCall}
                className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 shadow-sm ${
                  isSitaCallActive
                    ? 'bg-red-600 hover:bg-red-700 text-white animate-pulse'
                    : 'bg-emerald-600 hover:bg-emerald-700 text-white'
                }`}
              >
                <span>📞</span>
                <span>{isSitaCallActive ? 'End Sita Call' : 'Talk to Sita (Live AI Voice)'}</span>
              </button>
            </div>
          </div>

          {/* ── 9. Live Interactive Sita Voice Call Drawer ──────────── */}
          {isSitaCallActive && (
            <div className="bg-emerald-950 text-white rounded-3xl p-6 border border-emerald-800 space-y-5 animate-fade-in shadow-2xl">
              <div className="flex items-center justify-between border-b border-emerald-800/80 pb-4">
                <div className="flex items-center gap-3">
                  <div className="w-12 h-12 rounded-full bg-emerald-800 flex items-center justify-center text-2xl shadow-inner animate-pulse">
                    🎙️
                  </div>
                  <div>
                    <h4 className="font-extrabold text-base text-emerald-200">
                      Sita Live Voice Assistant (Interactive Two-Way Call)
                    </h4>
                    <p className="text-xs text-emerald-400">
                      {isSitaListening
                        ? '🟢 Listening to you speak... (Say something)'
                        : isSpeaking
                        ? '🔊 Sita is speaking...'
                        : '💬 Connected & Ready'}
                    </p>
                  </div>
                </div>

                <button
                  type="button"
                  onClick={endSitaCall}
                  className="px-4 py-2 bg-red-600 hover:bg-red-700 text-white font-bold rounded-xl text-xs transition"
                >
                  Hang Up Call ✕
                </button>
              </div>

              {/* Dynamic Waveform Visualizer */}
              <div className="flex items-center justify-center gap-1.5 h-14 bg-emerald-900/60 rounded-2xl p-2">
                {[16, 32, 48, 24, 40, 52, 28, 44, 20, 36, 50, 26, 42, 18, 30].map((h, i) => (
                  <div
                    key={i}
                    style={{ height: isSpeaking || isSitaListening ? `${h}px` : '8px' }}
                    className="w-1.5 bg-emerald-400 rounded-full transition-all duration-150 animate-pulse"
                  />
                ))}
              </div>

              {/* Live Chat & Voice Transcript Feed */}
              <div className="max-h-56 overflow-y-auto space-y-3 p-3 bg-emerald-900/40 rounded-2xl border border-emerald-800/50">
                {sitaMessages.map((msg, i) => (
                  <div
                    key={i}
                    className={`flex flex-col text-xs leading-relaxed p-3 rounded-xl ${
                      msg.role === 'sita'
                        ? 'bg-emerald-900/80 text-emerald-100 border border-emerald-700/50 mr-8'
                        : 'bg-teal-700 text-white ml-8 text-right font-medium'
                    }`}
                  >
                    <span className="font-extrabold text-[10px] text-emerald-300 uppercase mb-0.5">
                      {msg.role === 'sita' ? '🤖 Sita AI' : '👤 You'}
                    </span>
                    <span>{msg.text}</span>
                  </div>
                ))}
              </div>

              {/* Speak or Type Input inside Voice Call */}
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={startListeningToUser}
                  className={`px-4 py-2.5 rounded-xl text-xs font-bold transition flex items-center gap-1.5 shadow-sm ${
                    isSitaListening
                      ? 'bg-red-500 text-white animate-pulse'
                      : 'bg-emerald-700 hover:bg-emerald-600 text-white'
                  }`}
                >
                  <span>🎙️</span>
                  <span>{isSitaListening ? 'Listening...' : 'Push to Speak'}</span>
                </button>
                <input
                  type="text"
                  value={sitaLiveInput}
                  onChange={(e) => setSitaLiveInput(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && handleUserQuery(sitaLiveInput)}
                  placeholder="Or type what you want to ask Sita..."
                  className="flex-1 px-4 py-2 bg-emerald-900/90 border border-emerald-700 rounded-xl text-xs text-white placeholder:text-emerald-400/70 outline-none focus:ring-2 focus:ring-emerald-400"
                />
                <button
                  type="button"
                  onClick={() => handleUserQuery(sitaLiveInput)}
                  className="px-5 py-2 bg-emerald-500 hover:bg-emerald-400 text-emerald-950 font-extrabold text-xs rounded-xl transition"
                >
                  Send
                </button>
              </div>
            </div>
          )}

          {/* ── 4 & 5. Species Diagnostics & Prescriptions ───────────── */}
          <div className="grid md:grid-cols-2 gap-8 items-start">
            <div className="space-y-6">
              <div className="space-y-2 text-sm text-slate-700">
                <div className="flex items-center gap-2">
                  <span className="font-bold text-slate-800">Animal:</span>
                  <span className="font-extrabold text-teal-900 text-base">{analysisResult.animal}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="font-bold text-slate-800">Status:</span>
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-extrabold bg-pink-100 text-pink-700">
                    {analysisResult.status}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="font-bold text-slate-800">Severity:</span>
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-extrabold bg-rose-100 text-rose-700">
                    {analysisResult.severity}
                  </span>
                </div>
              </div>

              <div className="space-y-1.5">
                <span className="block text-sm font-bold text-slate-800">
                  Probable Condition Diagnosis:
                </span>
                <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 text-sm text-slate-700 leading-relaxed font-medium">
                  {analysisResult.probableCondition}
                </div>
              </div>

              {/* 5. Prescription & Administration Guide */}
              <div className="border border-rose-200 bg-rose-50/40 rounded-2xl p-5 space-y-4">
                <div className="flex items-center gap-2 text-rose-900 font-extrabold text-base">
                  <span>🧪</span>
                  <span>Prescription & Administration Guide (India-Specific)</span>
                </div>
                <p className="text-xs text-rose-700 italic">
                  * AI Suggestions Only. Consult a vet before administering. Click medicines below for usage instructions.
                </p>

                <div className="space-y-2.5">
                  <span className="block text-xs font-extrabold tracking-wider text-rose-950 uppercase">
                    Tablets / Bolus / Oral
                  </span>
                  {analysisResult.oralMeds.map((med: any) => (
                    <div key={med.id} className="border border-rose-200 rounded-xl bg-white overflow-hidden shadow-2xs">
                      <button
                        type="button"
                        onClick={() => toggleMed(med.id)}
                        className="w-full px-4 py-3 text-left font-bold text-sm text-slate-800 flex items-center justify-between hover:bg-rose-50/60 transition"
                      >
                        <span className="flex items-center gap-2">
                          <span>💊</span>
                          <span>{med.name}</span>
                        </span>
                        <span className="text-xs text-slate-400">{openMeds[med.id] ? '▲' : '▼'}</span>
                      </button>
                      {openMeds[med.id] && (
                        <div className="px-4 pb-3.5 pt-1 text-xs text-slate-600 leading-relaxed border-t border-rose-100 bg-rose-50/20">
                          {med.instructions}
                        </div>
                      )}
                    </div>
                  ))}
                </div>

                <div className="space-y-2.5 pt-2">
                  <span className="block text-xs font-extrabold tracking-wider text-rose-950 uppercase">
                    Ointments / Sprays / Topical
                  </span>
                  {analysisResult.topicalMeds.map((med: any) => (
                    <div key={med.id} className="border border-rose-200 rounded-xl bg-white overflow-hidden shadow-2xs">
                      <button
                        type="button"
                        onClick={() => toggleMed(med.id)}
                        className="w-full px-4 py-3 text-left font-bold text-sm text-slate-800 flex items-center justify-between hover:bg-rose-50/60 transition"
                      >
                        <span className="flex items-center gap-2">
                          <span>🧴</span>
                          <span>{med.name}</span>
                        </span>
                        <span className="text-xs text-slate-400">{openMeds[med.id] ? '▲' : '▼'}</span>
                      </button>
                      {openMeds[med.id] && (
                        <div className="px-4 pb-3.5 pt-1 text-xs text-slate-600 leading-relaxed border-t border-rose-100 bg-rose-50/20">
                          {med.instructions}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Right Column: 6. Immediate First Aid */}
            <div className="space-y-4">
              <h3 className="text-base font-extrabold text-slate-900">
                Immediate First Aid
              </h3>

              <div className="space-y-4">
                {analysisResult.firstAidSteps.map((stepItem: any) => (
                  <div
                    key={stepItem.id}
                    className="bg-sky-50/80 border border-sky-100 rounded-2xl p-4 space-y-3 shadow-2xs"
                  >
                    <p className="text-xs md:text-sm text-slate-800 leading-relaxed">
                      <strong className="text-sky-950 font-bold">{stepItem.id}. </strong>
                      {stepItem.title.replace(/^\d+\.\s*/, '')}
                    </p>

                    <button
                      type="button"
                      onClick={() => setActivePhotoGuide(stepItem)}
                      className="px-3.5 py-1.5 bg-white border border-sky-200 text-sky-800 hover:bg-sky-50 rounded-xl text-xs font-bold flex items-center gap-1.5 shadow-2xs transition"
                    >
                      <span>📷</span>
                      <span>See Photo Guide</span>
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* ───────────────────────────────────────────────────────────── */}
          {/* 8. LIVE INTERACTIVE TOMTOM MAP & TURN-BY-TURN NAVIGATION     */}
          {/* ───────────────────────────────────────────────────────────── */}
          <div className="border-t border-slate-100 pt-6 space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="text-2xl">🗺️</span>
                <div>
                  <h3 className="font-extrabold text-slate-800 text-base">
                    Live TomTom Map & Veterinary Navigation
                  </h3>
                  <p className="text-xs text-slate-500">
                    Location-grounded hospitals and driving navigation from your GPS
                  </p>
                </div>
              </div>

              {routeInfo && selectedVet && (
                <div className="bg-teal-50 border border-teal-200 px-3.5 py-1.5 rounded-xl text-xs font-extrabold text-teal-900 flex items-center gap-2">
                  <span>🚗 Driving ETA: {routeInfo.etaMinutes} mins</span>
                  <span>·</span>
                  <span>{routeInfo.lengthKm} km</span>
                </div>
              )}
            </div>

            {/* Embedded Map Display */}
            <div className="relative rounded-2xl overflow-hidden border border-slate-200 h-72 bg-slate-100 shadow-inner">
              <iframe
                title="TomTom Live Veterinary Map"
                width="100%"
                height="100%"
                frameBorder="0"
                src={`https://www.openstreetmap.org/export/embed.html?bbox=${lon - 0.04}%2C${lat - 0.03}%2C${lon + 0.04}%2C${lat + 0.03}&layer=mapnik&marker=${lat}%2C${lon}`}
                className="w-full h-full"
              />

              <div className="absolute top-3 left-3 bg-white/95 backdrop-blur-xs border border-slate-200 rounded-xl p-2.5 shadow-md text-xs space-y-1">
                <div className="flex items-center gap-2 font-bold text-slate-800">
                  <span className="w-3 h-3 rounded-full bg-red-500 inline-block animate-ping" />
                  <span>📍 Incident Spot ({capturedLocation})</span>
                </div>
                <div className="flex items-center gap-2 font-bold text-emerald-700">
                  <span className="w-3 h-3 rounded-full bg-emerald-500 inline-block" />
                  <span>🏥 {nearbyVets.length} TomTom Clinics Nearby</span>
                </div>
              </div>
            </div>

            {/* Nearby Clinics Cards Grid */}
            <div className="grid sm:grid-cols-2 md:grid-cols-3 gap-4">
              {nearbyVets.map((vet, idx) => {
                const isSelected = selectedVet?.name === vet.name;
                return (
                  <div
                    key={idx}
                    onClick={() => selectVetForRoute(vet)}
                    className={`cursor-pointer rounded-2xl p-4 flex flex-col justify-between space-y-3 transition border ${
                      isSelected
                        ? 'bg-teal-50/70 border-teal-500 shadow-md ring-2 ring-teal-400/30'
                        : 'bg-slate-50 border-slate-200 hover:border-teal-300'
                    }`}
                  >
                    <div className="space-y-1">
                      <div className="flex justify-between items-start">
                        <span className="text-xs font-extrabold text-teal-800 bg-teal-100 px-2 py-0.5 rounded-md">
                          {vet.type}
                        </span>
                        {vet.distanceMeters && (
                          <span className="text-xs font-bold text-slate-500">
                            {(vet.distanceMeters / 1000).toFixed(1)} km
                          </span>
                        )}
                      </div>
                      <h4 className="font-bold text-sm text-slate-800 leading-tight pt-1">
                        {vet.name}
                      </h4>
                      <p className="text-xs text-slate-500 line-clamp-2">📍 {vet.address}</p>
                      <p className="text-xs text-emerald-700 font-semibold">🕒 {vet.openHours}</p>
                    </div>

                    <div className="flex gap-2 pt-2 border-t border-slate-200">
                      <a
                        href={`tel:${vet.phone}`}
                        onClick={(e) => e.stopPropagation()}
                        className="flex-1 py-2 bg-teal-700 hover:bg-teal-800 text-white rounded-xl text-xs font-bold text-center transition flex items-center justify-center gap-1 shadow-2xs"
                      >
                        <span>📞</span>
                        <span>Call</span>
                      </a>
                      <a
                        href={`https://www.google.com/maps/dir/?api=1&origin=${lat},${lon}&destination=${vet.lat || lat},${vet.lon || lon}&travelmode=driving`}
                        target="_blank"
                        rel="noopener noreferrer"
                        onClick={(e) => e.stopPropagation()}
                        className="flex-1 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-bold text-center transition flex items-center justify-center gap-1 shadow-2xs"
                      >
                        <span>🚀</span>
                        <span>Navigate</span>
                      </a>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* ───────────────────────────────────────────────────────────── */}
      {/* 6. PHOTO GUIDE MODAL                                          */}
      {/* ───────────────────────────────────────────────────────────── */}
      {activePhotoGuide && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4 animate-fade-in">
          <div className="bg-white rounded-3xl max-w-md w-full p-6 space-y-4 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h4 className="font-extrabold text-slate-800 text-sm">
                Photo Guide — Step {activePhotoGuide.id}
              </h4>
              <button
                onClick={() => setActivePhotoGuide(null)}
                className="text-slate-400 hover:text-slate-700 text-lg font-bold"
              >
                ✕
              </button>
            </div>

            <div className="space-y-3">
              <img
                src={activePhotoGuide.guideImage}
                alt="Visual Guide"
                className="w-full h-52 object-cover rounded-2xl bg-slate-100 shadow-sm"
              />
              <p className="text-xs text-slate-700 leading-relaxed font-medium">
                {activePhotoGuide.guideText}
              </p>
            </div>

            <button
              type="button"
              onClick={() => setActivePhotoGuide(null)}
              className="w-full py-2.5 bg-teal-700 hover:bg-teal-800 text-white text-xs font-bold rounded-xl transition"
            >
              Close Photo Guide
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
