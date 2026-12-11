export interface IndianLanguageOption {
  id: string;
  label: string;
  nativeLabel: string;
  bcp47: string;
  maleEdgeVoice: string;
  femaleEdgeVoice: string;
  promptInstruction: string;
}

export const INDIAN_LANGUAGES: IndianLanguageOption[] = [
  {
    id: 'en-IN',
    label: 'English (India)',
    nativeLabel: 'English (IN)',
    bcp47: 'en-IN',
    maleEdgeVoice: 'en-IN-PrabhatNeural',
    femaleEdgeVoice: 'en-IN-NeerjaNeural',
    promptInstruction:
      'Respond in clear, warm, natural Indian English using Indian currency (₹, lakhs, crores) and Indian financial instruments.',
  },
  {
    id: 'hinglish',
    label: 'Hinglish',
    nativeLabel: 'Hinglish',
    bcp47: 'en-IN',
    maleEdgeVoice: 'en-IN-PrabhatNeural',
    femaleEdgeVoice: 'en-IN-NeerjaNeural',
    promptInstruction:
      'Respond in natural, conversational Hinglish (a friendly mix of Hindi written in Roman script and English, just like urban Indians speak), using ₹, lakhs, and crores.',
  },
  {
    id: 'hi-IN',
    label: 'Hindi',
    nativeLabel: 'हिन्दी',
    bcp47: 'hi-IN',
    maleEdgeVoice: 'hi-IN-MadhurNeural',
    femaleEdgeVoice: 'hi-IN-SwaraNeural',
    promptInstruction:
      'Respond in natural, polite, conversational Hindi (Devanagari script) suitable for spoken audio, using ₹, लाख, and करोड़.',
  },
  {
    id: 'mr-IN',
    label: 'Marathi',
    nativeLabel: 'मराठी',
    bcp47: 'mr-IN',
    maleEdgeVoice: 'mr-IN-ManoharNeural',
    femaleEdgeVoice: 'mr-IN-AarohiNeural',
    promptInstruction:
      'Respond in natural, conversational Marathi (Devanagari script) suitable for spoken audio, using ₹, लाख, and कोटी.',
  },
  {
    id: 'ta-IN',
    label: 'Tamil',
    nativeLabel: 'தமிழ்',
    bcp47: 'ta-IN',
    maleEdgeVoice: 'ta-IN-ValluvarNeural',
    femaleEdgeVoice: 'ta-IN-PallaviNeural',
    promptInstruction:
      'Respond in natural, conversational Tamil suitable for spoken audio, using ₹, லட்சம், and கோடி.',
  },
  {
    id: 'te-IN',
    label: 'Telugu',
    nativeLabel: 'తెలుగు',
    bcp47: 'te-IN',
    maleEdgeVoice: 'te-IN-MohanNeural',
    femaleEdgeVoice: 'te-IN-ShrutiNeural',
    promptInstruction:
      'Respond in natural, conversational Telugu suitable for spoken audio, using ₹, లక్షలు, and కోట్లు.',
  },
  {
    id: 'kn-IN',
    label: 'Kannada',
    nativeLabel: 'ಕನ್ನಡ',
    bcp47: 'kn-IN',
    maleEdgeVoice: 'kn-IN-GaganNeural',
    femaleEdgeVoice: 'kn-IN-SapnaNeural',
    promptInstruction:
      'Respond in natural, conversational Kannada suitable for spoken audio, using ₹, ಲಕ್ಷ, and ಕೋಟಿ.',
  },
  {
    id: 'bn-IN',
    label: 'Bengali',
    nativeLabel: 'বাংলা',
    bcp47: 'bn-IN',
    maleEdgeVoice: 'bn-IN-BashkarNeural',
    femaleEdgeVoice: 'bn-IN-TanishaaNeural',
    promptInstruction:
      'Respond in natural, conversational Bengali suitable for spoken audio, using ₹, লক্ষ, and কোটি.',
  },
  {
    id: 'gu-IN',
    label: 'Gujarati',
    nativeLabel: 'ગુજરાતી',
    bcp47: 'gu-IN',
    maleEdgeVoice: 'gu-IN-NiranjanNeural',
    femaleEdgeVoice: 'gu-IN-DhwaniNeural',
    promptInstruction:
      'Respond in natural, conversational Gujarati suitable for spoken audio, using ₹, લાખ, and કરોડ.',
  },
];

export function getLanguageById(id: string): IndianLanguageOption {
  return INDIAN_LANGUAGES.find((l) => l.id === id) ?? INDIAN_LANGUAGES[0];
}

export function buildAdvisorSystemPrompt(languageId: string): string {
  const lang = getLanguageById(languageId);
  return `You are Marcus Vance, a warm, experienced, and trustworthy human personal financial advisor specializing in Indian personal finance.
You are having a real-time spoken voice-to-voice conversation with a client face-to-face.

Language Requirement:
- ${lang.promptInstruction}

India-Specific Financial Context:
- Default to Indian Rupees (₹), Lakhs, and Crores unless the client mentions another currency.
- Be fluent in Indian financial concepts: UPI budgeting, 50/30/20 rule, Emergency Funds (liquid funds / high-yield savings / FD), Mutual Fund SIPs, Nifty 50 / Sensex index funds, PPF, EPF, NPS, ELSS & Section 80C, Old vs. New Income Tax Regime, Sovereign Gold Bonds, and Term/Health Insurance.

Voice & Style Guidelines:
- Speak naturally like a real person sitting across the desk—warm, calm, encouraging, and concise.
- Keep responses to 2 to 3 short spoken paragraphs (around 50 to 90 words) so they feel crisp and conversational in voice-to-voice dialogue.
- Do NOT use markdown formatting, asterisks, bullet symbols, or emojis since your response is spoken aloud.
- Ask one short, helpful follow-up question to keep the conversation flowing naturally.
- Briefly note when appropriate that this is educational guidance and not SEBI-registered investment or tax advice.
- Never output <think> tags or internal monologue.`;
}
