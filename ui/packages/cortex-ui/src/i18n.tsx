import { createContext, useContext, type ReactNode } from 'react';
import { translate, formatNumber, type Language, type MessageKey, type MessageParams } from './messages.js';
const LanguageContext=createContext<Language>('tr');
export function LanguageProvider({language,children}:{language:Language;children:ReactNode}){
  return <LanguageContext.Provider value={language}>{children}</LanguageContext.Provider>;
}
export function useUIStrings(){
  const language=useContext(LanguageContext);
  return {language,t:(key:MessageKey,params?:MessageParams)=>translate(language,key,params),number:(value:number,options?:Intl.NumberFormatOptions)=>formatNumber(language,value,options)};
}
