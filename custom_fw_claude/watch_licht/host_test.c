/* #claude  Spielt am Mac ein iPhone nach (SoftDevice und Register nachgebildet). */
#define HOST_TEST
#define SVCALL_AS_NORMAL_FUNCTION
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include "main.c"
#undef assert
#define assert(x) do { if (!(x)) { printf("FEHLER Zeile %d: %s\n", __LINE__, #x); return 1; } } while (0)
static uint32_t out, fed, pwm_en, flash[1024]; static int pressed, volt=850, charging, adc_dead, adc_n;
uint32_t rd(uint32_t a){ if(a==IN) return (pressed?0:1u<<BTN)|(charging?0:1u<<CHG); if(a>=ADC+0x100&&a<=ADC+0x114) return !adc_dead; return a==PWM+0x104; }
void wr(uint32_t a,uint32_t v){ if(a==OUTSET)out|=v; else if(a==OUTCLR)out&=~v; else if(a==0x40010600UL)fed++; else if(a==PWM+0x500)pwm_en=v; else if(a==ADC+4){adc_buf=volt;adc_n++;} }
const void *flash_ptr(uint32_t a){ (void)a; return flash; }
/* Ereignis-Warteschlange */
static struct { _Alignas(16) uint8_t b[256]; uint16_t n; } evq[64]; static int eh,et; static uint32_t socq[16]; static int sh,st;
static ble_evt_t *ev_new(uint16_t id){ memset(evq[eh%64].b,0,256); evq[eh%64].n=200; ble_evt_t*e=(void*)evq[eh%64].b; eh++; e->header.evt_id=id; return e; }
uint32_t sd_ble_evt_get(uint8_t*d,uint16_t*l){ if(eh==et) return NRF_ERROR_NOT_FOUND; uint16_t n=*l<256?*l:256; memcpy(d,evq[et%64].b,n); et++; return 0; }
uint32_t sd_evt_get(uint32_t*e){ if(sh==st) return NRF_ERROR_NOT_FOUND; *e=socq[st++%16]; return 0; }
static int advs,auths,replies,keyhit,enabled,erases,writes,deny,ncp,flash_fail,phase;
static int refused, kicks, cps, mute; static uint8_t lastcp[12]; static const char *datum="20261227T150000"; static ble_gap_enc_key_t *own;
uint32_t sd_softdevice_enable(nrf_clock_lf_cfg_t const*c,nrf_fault_handler_t f){(void)f; enabled=c->source==0; return 0;}
uint32_t sd_ble_enable(ble_enable_params_t*p,uint32_t*r){(void)p;(void)r;return 0;}
uint32_t sd_ble_gap_device_name_set(ble_gap_conn_sec_mode_t const*a,uint8_t const*b,uint16_t c){(void)a;(void)b;(void)c;return 0;}
uint32_t sd_ble_uuid_vs_add(ble_uuid128_t const*a,uint8_t*t){static uint8_t n=2;(void)a;*t=n++;return 0;}
uint32_t sd_ble_gap_adv_data_set(uint8_t const*a,uint8_t n,uint8_t const*b,uint8_t m){(void)a;(void)b;return n<=31&&m<=31?0:1;}
uint32_t sd_ble_gap_adv_start(ble_gap_adv_params_t const*p){(void)p;advs++;return 0;}
uint32_t sd_ble_gap_authenticate(uint16_t c,ble_gap_sec_params_t const*s){(void)c;(void)s;auths++;return 0;}
uint32_t sd_ble_gap_sec_params_reply(uint16_t c,uint8_t s,ble_gap_sec_params_t const*p,ble_gap_sec_keyset_t const*k){(void)c;(void)p; if(s){refused++; return k||p;} replies++; own=k->keys_own.p_enc_key; return 0;}
uint32_t sd_ble_gap_sec_info_reply(uint16_t c,ble_gap_enc_info_t const*e,ble_gap_irk_t const*i,ble_gap_sign_info_t const*s){(void)c;(void)i;(void)s; keyhit=e&&e->ltk[3]==0x5A; return 0;}
uint32_t sd_ble_gap_disconnect(uint16_t c,uint8_t r){(void)c;(void)r;kicks++;return 0;}
uint32_t sd_ble_gap_conn_param_update(uint16_t c,ble_gap_conn_params_t const*p){(void)c; cps++; return !(p->max_conn_interval*(p->slave_latency+1)*125/100<=2000 && p->max_conn_interval*(p->slave_latency+1)*3*125/100 < p->conn_sup_timeout*10);}
uint32_t sd_ble_gatts_sys_attr_set(uint16_t c,uint8_t const*p,uint16_t l,uint32_t f){(void)c;(void)p;(void)l;(void)f;return 0;}
uint32_t sd_ble_user_mem_reply(uint16_t c,ble_user_mem_block_t const*b){(void)c;(void)b;return 0;}
uint32_t sd_ble_gattc_hv_confirm(uint16_t c,uint16_t h){(void)c;(void)h;return 0;}
uint32_t sd_flash_page_erase(uint32_t p){ if(p!=0x27) return 1; erases++; if(flash_fail){flash_fail--; socq[sh++%16]=NRF_EVT_FLASH_OPERATION_ERROR;} else {memset(flash,0xFF,4096); socq[sh++%16]=NRF_EVT_FLASH_OPERATION_SUCCESS;} return 0;}
uint32_t sd_flash_write(uint32_t*const d,uint32_t const*const s,uint32_t n){ if((uintptr_t)d!=0x27000) return 1; writes++; memcpy(flash,s,n*4); socq[sh++%16]=NRF_EVT_FLASH_OPERATION_SUCCESS; return 0;}
/* GATT des iPhones: Dienst 40..52, NS=42 (CCCD 43), CP=46, DS=49 (CCCD 50) */
uint32_t sd_ble_gattc_primary_services_discover(uint16_t c,uint16_t s,ble_uuid_t const*u){(void)c;(void)s;(void)u; ble_evt_t*e=ev_new(BLE_GATTC_EVT_PRIM_SRVC_DISC_RSP); if(phase==0){e->evt.gattc_evt.gatt_status=BLE_GATT_STATUS_ATTERR_ATTRIBUTE_NOT_FOUND;} else {e->evt.gattc_evt.params.prim_srvc_disc_rsp.count=1; e->evt.gattc_evt.params.prim_srvc_disc_rsp.services[0].handle_range=(ble_gattc_handle_range_t){40,52};} return 0;}
uint32_t sd_ble_gattc_characteristics_discover(uint16_t c,ble_gattc_handle_range_t const*r){(void)c; static const uint16_t H[3]={42,46,49}; static const int K[3]={1,2,3}; ble_evt_t*e=ev_new(BLE_GATTC_EVT_CHAR_DISC_RSP); for(int i=0;i<3;i++) if(H[i]-1>=r->start_handle){ ble_gattc_char_t*x=e->evt.gattc_evt.params.char_disc_rsp.chars; e->evt.gattc_evt.params.char_disc_rsp.count=1; x->uuid=uuid[K[i]]; x->handle_value=H[i]; return 0;} e->evt.gattc_evt.gatt_status=BLE_GATT_STATUS_ATTERR_ATTRIBUTE_NOT_FOUND; return 0;}
uint32_t sd_ble_gattc_descriptors_discover(uint16_t c,ble_gattc_handle_range_t const*r){(void)c; ble_evt_t*e=ev_new(BLE_GATTC_EVT_DESC_DISC_RSP); ble_gattc_evt_desc_disc_rsp_t*d=&e->evt.gattc_evt.params.desc_disc_rsp; for(uint16_t h=r->start_handle;h<=r->end_handle&&d->count<4;h++){ d->descs[d->count].handle=h; d->descs[d->count].uuid.type=1; d->descs[d->count++].uuid.uuid=(h==43||h==50)?0x2902:0x2800; } return 0;}
uint32_t sd_ble_gattc_write(uint16_t c,ble_gattc_write_params_t const*w){(void)c; ble_evt_t*e=ev_new(BLE_GATTC_EVT_WRITE_RSP); if(w->handle==46){ncp++;if(w->len!=12) return 1; memcpy(lastcp,w->p_value,12);} else if(w->handle!=43&&w->handle!=50) return 1; else if(deny){deny--; e->evt.gattc_evt.gatt_status=BLE_GATT_STATUS_ATTERR_INSUF_AUTHORIZATION;} return 0;}
static void run_ticks(int n){ while(n--){ ticks++; for(int i=0;i<12;i++) app_poll(); } }
static void connect_(void){ ev_new(BLE_GAP_EVT_CONNECTED)->evt.gap_evt.conn_handle=0; run_ticks(1); }
static void secure(void){ ble_evt_t*e=ev_new(BLE_GAP_EVT_CONN_SEC_UPDATE); e->evt.gap_evt.params.conn_sec_update.conn_sec.sec_mode.sm=1; e->evt.gap_evt.params.conn_sec_update.conn_sec.sec_mode.lv=2; run_ticks(1); }
static void hvx(uint16_t h,const uint8_t*d,int n){ ble_evt_t*e=ev_new(BLE_GATTC_EVT_HVX); ble_gattc_evt_hvx_t*x=&e->evt.gattc_evt.params.hvx; x->handle=h;x->type=1;x->len=n;memcpy(x->data,d,n); }
static void answer(const uint8_t*cp,const char*tt,const char*m,int frag){ uint8_t r[128]; int o=0; memcpy(r,cp,5); o=5; const char*s[3]={tt,m,datum}; static const int id[3]={1,3,5}; for(int i=0;i<3;i++){ int l=strlen(s[i]); if(l>32)l=32; r[o++]=id[i]; r[o++]=l; r[o++]=0; memcpy(r+o,s[i],l); o+=l; }
  for(int i=0;i<o;i+=frag) hvx(49,r+i,o-i<frag?o-i:frag); run_ticks(1); }
static void announce(uint32_t uid,int id,int flags){ uint8_t n[8]={id,flags,0,1,uid,uid>>8,uid>>16,uid>>24}; hvx(42,n,8); }
static void notify(uint32_t uid,int flags,const char*tt,const char*m,int frag){ int before=ncp; announce(uid,0,flags); run_ticks(2); if(ncp!=before) answer(lastcp,tt,m,frag); }
static void drop(void){ ev_new(BLE_GAP_EVT_DISCONNECTED); run_ticks(1); }
static void rejoin(void){ connect_(); ble_evt_t*e=ev_new(BLE_GAP_EVT_SEC_INFO_REQUEST); e->evt.gap_evt.params.sec_info_request.master_id.ediv=0x1234; e->evt.gap_evt.params.sec_info_request.master_id.rand[2]=7; run_ticks(1); secure(); run_ticks(3); }
int main(void){
  app_init(); run_ticks(3); assert(enabled&&advs==1&&!bond_ok());
  connect_(); run_ticks(40); assert(auths==1);
  ev_new(BLE_GAP_EVT_SEC_PARAMS_REQUEST); run_ticks(1); assert(replies==1&&own);
  own->master_id.ediv=0x1234; own->master_id.rand[2]=7; own->enc_info.ltk[3]=0x5A; own->enc_info.ltk_len=16;
  secure(); flash_fail=1;
  ble_evt_t*e=ev_new(BLE_GAP_EVT_AUTH_STATUS); e->evt.gap_evt.params.auth_status.bonded=1; run_ticks(10);
  assert(erases==2&&writes==1&&fl==FL_IDLE); assert(!memcmp(flash,&bond,sizeof bond)&&bond_ok()); puts("Koppeln + Speichern (mit Flash-Fehler) OK");
  assert(anc!=A_READY); phase=1; deny=1; run_ticks(5*HZ+2); assert(anc!=A_READY); run_ticks(5*HZ+2); assert(anc==A_READY); assert(h_cccd[1]==43&&h_cccd[3]==50); puts("Mitteilungsdienst spaet / Erlaubnis verweigert -> spaeter OK");
  datum="20261227T140000"; notify(1,4,"Kurzbefehle","Firefly an",20); assert(!light&&ncp==1); puts("Alter Befehl nach dem Start wird nur gemerkt OK");
  datum="20261227T150000";
  notify(2,0,"Oma","Hallo, wie gehts?",20); assert(!light);
  notify(20,0,"Kurzbefehle","Firefly anzeigen",20); assert(!light); notify(21,0,"Fireflyan","",20); assert(!light); notify(22,0,"Firefly","Anleitung",20); assert(!light);
  notify(3,0,"Kurzbefehle","Firefly an",20); assert(light&&pwm_en==1);
  notify(4,0,"Firefly aus","",7); assert(!light&&pwm_en==0);
  notify(5,0,"FIREFLY AN","x",13); assert(light);
  notify(6,0,"Ein sehr langer Titel mit mehr als 32 Zeichen","Text: Firefly aus!",20); assert(!light);
  notify(7,0,"Firefly","an",20); assert(light); notify(8,0,"Firefly","Aus",20); assert(!light); puts("Mitteilungen an/aus/fremd/aehnlich/zerstueckelt OK");
  { int c0=ncp; uint8_t alt[12]; announce(9,0,0); run_ticks(2); memcpy(alt,lastcp,12); assert(ncp==c0+1); run_ticks(6*HZ+2); assert(ncp==c0+2&&lastcp[1]==9); answer(lastcp,"Firefly an","",20); assert(light); 
    announce(10,0,0); run_ticks(2); answer(alt,"Firefly an","",20); assert(light&&req_busy); answer(lastcp,"Firefly aus","",20); assert(!light); puts("Verlorene Antwort wird neu angefragt, alte Antwort stoert nicht OK");
    announce(11,0,0); run_ticks(19*HZ); assert(!cur_on&&!req_busy); }
  { for(int i=0;i<150;i++) announce(1000+i,0,4), run_ticks(1); announce(12,0,0); run_ticks(1); answer(lastcp,"alt","",20); run_ticks(1); assert(lastcp[1]==12&&lastcp[2]==0); answer(lastcp,"Firefly an","",20); assert(light);
    int k=0; while((cur_on||q_old.h!=q_old.t)&&k++<400){ run_ticks(1); if(req_busy) answer(lastcp,"alt","",20); } assert(k<400&&light); run_ticks(11*HZ); assert(seeded&&cps==1&&cp_done); puts("150 alte Mitteilungen, neue hat Vorrang, danach Stromsparen OK"); }
  notify(13,0,"Firefly aus","",20); assert(!light);
  notify(14,0,"Firefly an","",20); int a=advs; drop(); run_ticks(2); assert(advs==a+1&&conn==BLE_CONN_HANDLE_INVALID&&light);
  memset(&bond,0,sizeof bond); memcpy(&bond,flash,sizeof bond);
  connect_(); e=ev_new(BLE_GAP_EVT_SEC_INFO_REQUEST); e->evt.gap_evt.params.sec_info_request.master_id.ediv=0x1234; e->evt.gap_evt.params.sec_info_request.master_id.rand[2]=7; run_ticks(1); assert(keyhit);
  secure(); run_ticks(3); assert(anc==A_READY); notify(11,0,"Firefly aus","",20); assert(!light); puts("Neu verbinden mit gespeichertem Schluessel OK");
  drop(); rejoin(); datum="20261227T145000"; notify(30,4,"Firefly an","",20); assert(!light);
  datum="20261227T173000"; notify(31,4,"Firefly an","",20); assert(light); datum="20261227T173000"; notify(32,4,"Firefly an","",20);
  pressed=1; run_ticks(5); pressed=0; run_ticks(2); assert(!light); drop(); rejoin(); notify(33,4,"Firefly an","",20); assert(!light);
  datum="20261228T080000"; notify(34,4,"Firefly an","",20); assert(light); datum="20261228T090000"; notify(35,4,"Firefly aus","",20); assert(!light);
  datum="20261228T070000"; notify(36,0,"Firefly an","",20); assert(light); notify(37,0,"Firefly aus","",20); assert(!light); puts("Verpasster Trainingsstart wird nachgeholt, alter nicht OK");
  drop(); run_ticks(61*HZ); connect_(); ev_new(BLE_GAP_EVT_SEC_PARAMS_REQUEST); run_ticks(1); assert(refused==1&&replies==1); { int k=kicks; run_ticks(61*HZ); assert(kicks==k+1); }
  pressed=1; run_ticks(5); pressed=0; run_ticks(2); light_set(0); ev_new(BLE_GAP_EVT_SEC_PARAMS_REQUEST); run_ticks(1); assert(replies==2); puts("Fremde duerfen nicht koppeln, nach Tastendruck schon OK");
  drop(); connect_(); e=ev_new(BLE_GAP_EVT_SEC_INFO_REQUEST); e->evt.gap_evt.params.sec_info_request.master_id.ediv=0x9999; run_ticks(1); assert(!keyhit); puts("Fremdes Geraet bekommt keinen Schluessel OK");
  pressed=1; run_ticks(5); pressed=0; run_ticks(2); assert(light); pressed=1; run_ticks(5); pressed=0; run_ticks(2); assert(!light);
  assert(adc_n>5); light_set(1); volt=745; run_ticks(41*HZ); assert(bat_low&&light); volt=728; run_ticks(15*HZ); volt=740; run_ticks(20*HZ); assert(light); volt=728; run_ticks(41*HZ); assert(!light&&bat_cut);
  volt=750; run_ticks(20*HZ); light_set(1); assert(!light); charging=1; run_ticks(11*HZ); light_set(1); assert(light&&!bat_cut&&!bat_low); charging=0; volt=850; run_ticks(11*HZ);
  adc_dead=1; run_ticks(100*HZ); assert(light); adc_dead=0; volt=0; run_ticks(100*HZ); assert(light); volt=850; light_set(0); puts("Akku: Warnung, Abschalten, Laden, kaputte Messung OK");
  uint32_t f=fed; run_ticks(100); assert(fed==f+100);
  pressed=1; run_ticks(3*HZ+2); f=fed; run_ticks(HZ); assert(quit&&fed==f&&!light); puts("Taste kurz / 3 s halten -> Watchdog laeuft ab OK");
  quit=0; pressed=0; btn_ok=0; ticks=LIMIT_S*HZ-5; run_ticks(3); assert(!quit); run_ticks(5); assert(quit);
  quit=0; btn_ok=1; run_ticks(5); assert(!quit); ticks=LIMIT_OK_S*HZ-5; run_ticks(3); assert(!quit); run_ticks(5); assert(quit); puts("Zeitlimit 60 min, mit bewiesener Taste 12 h OK");
  puts("ALLE OK"); return 0; }
