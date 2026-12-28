/* #claude  Bewirft die Firmware-Logik am Mac mit Zufallsdaten; der Compiler meldet jeden Speicherfehler. */
#define HOST_TEST
#define SVCALL_AS_NORMAL_FUNCTION
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define mode_t fw_mode_t      /* Name ist auf dem Mac schon vergeben */
#include "main.c"
static void ende(int z){ fprintf(stderr,"Pruefung in Zeile %d\n",z); abort(); }
#define abort() ende(__LINE__)
static int plans; static long shows, uses, offs;
static uint32_t flash[1024]; static int down, volt = 850, lader;
static unsigned R(unsigned n){ return n ? (unsigned)rand() % n : 0; }
uint32_t rd(uint32_t a){ if(a==IN) return (down?0:1u<<BTN)|(lader?0:1u<<CHG); return (a>=ADC+0x100&&a<=ADC+0x114)||a==PWM+0x104; }
void wr(uint32_t a,uint32_t v){ if(a==ADC+4) adc_buf=(int16_t)volt; if(a==PWM+8) for(int i=0;i<4;i++) if(seq[i]>1000) abort(); (void)v; }
const void *flash_ptr(uint32_t a){ (void)a; return flash; }
uint32_t sd_ppi_channel_assign(uint8_t c,const volatile void*e,const volatile void*t){(void)e;(void)t;if(c>1)abort();return 0;} uint32_t sd_ppi_channel_enable_set(uint32_t m){if(m!=3)abort();return rand()%20?0:17;} uint32_t sd_ppi_channel_enable_clr(uint32_t m){if(m!=3)abort();return 0;}
#define OK1 return R(20)==0 ? 17 : 0
static struct { _Alignas(16) uint8_t b[80]; } q[64]; static int horcht, sc_hakt, von_hand; static int qh_, qt_; static uint32_t soc[4]; static int sn;
/* Funk wie im SoftDevice: laeuft 0 = nichts, 1 = verbindbar, 2 = zum Mithoeren; immer nur eine Werbung, verbindbar nur ohne Verbindung. hakt: Beenden wurde abgelehnt */
static int laeuft, link_, hakt, akku_sig, wild, los, ad_n; static long mithoer, sig_n;
uint32_t sd_ble_evt_get(uint8_t*d,uint16_t*l){ if(qh_==qt_) return 5; if(horcht&&R(4)==0) ticks++; if(*l<71) abort(); memcpy(d,q[qt_++%64].b,71); ble_evt_t*e=(void*)d;
  if(e->header.evt_id==BLE_GAP_EVT_CONNECTED){ if(link_||(!wild&&laeuft!=1)) e->header.evt_id=BLE_GATTS_EVT_TIMEOUT-1; else { link_=1; laeuft=0; if(e->evt.gap_evt.conn_handle==BLE_CONN_HANDLE_INVALID) e->evt.gap_evt.conn_handle=1; } }
  if(e->header.evt_id==BLE_GAP_EVT_DISCONNECTED){ if(!link_&&!wild) e->header.evt_id=BLE_GATTS_EVT_TIMEOUT-1; else { link_=0; von_hand=1; } } return 0; }
uint32_t sd_evt_get(uint32_t*e){ if(!sn) return 5; *e=soc[--sn]; return 0; }
uint32_t sd_softdevice_enable(nrf_clock_lf_cfg_t const*c,nrf_fault_handler_t f){(void)c;(void)f;return 0;}
uint32_t sd_ble_enable(ble_enable_params_t*p,uint32_t*r){(void)p;(void)r;return 0;}
/* Name: gap_ und ad_ sind, was der SoftDevice zuletzt angenommen hat. klein: eigene Pruefung, anders gerechnet als name_ok */
static uint8_t gap_[13],ad_[13]; static long tauf,tauf_nein,name_oft; static int start_f;
static int soll_name(const uint8_t*s,int n){ if(n<0||n>12) return 0; if(n&&(s[0]==32||s[n-1]==32)) return 0; char t[16]={0}; for(int i=0;i<n;i++){ if(!s[i]) return 0; t[i]=s[i]; } if(strcasestr(t,"ffpvt")||strcasestr(t,"dfu")||strcasestr(t,"lumos")||strcasestr(t,"lmm")) return 0;
  for(int i=0;i<n;){ int l=0; for(;l<8&&s[i]&(0x80>>l);l++){} if(l==1||l>4) return 0; if(!l){ if(s[i]<32||s[i]==127) return 0; i++; continue; } if(i+l>n) return 0; uint32_t u=s[i]&(0xFF>>(l+1)); for(int k=1;k<l;k++){ if(s[i+k]>>6!=2) return 0; u=u*64+s[i+k]%64; }
    static const uint32_t ab[5]={0,0,0x80,0x800,0x10000}; if(u<ab[l]||u>0x10FFFF||(u>>11)==27||u<0xA0) return 0; i+=l; } return 1; }
static int heisst(const uint8_t*b,int n){ return own_name.n?n==own_name.n&&!memcmp(b,own_name.s,n):n==7&&!memcmp(b,"Firefly",7); }
uint32_t sd_ble_gap_device_name_set(ble_gap_conn_sec_mode_t const*a,uint8_t const*b,uint16_t c){ if(a->sm||a->lv||c<1||c>12) abort(); if((los||own_name.n)&&R(start_f?2:20)==0) return R(2)?17:9; gap_[0]=c; memcpy(gap_+1,b,c); return 0; }
uint32_t sd_ble_uuid_vs_add(ble_uuid128_t const*a,uint8_t*t){static uint8_t n=2;(void)a;*t=n++;return 0;}
static void teile(uint8_t const*a,int n){ int i=0; if(n<3||n>31) abort(); while(i<n){ if(!a[i]) abort(); i+=a[i]+1; } if(i!=n) abort(); }
uint32_t sd_ble_gap_adv_data_set(uint8_t const*a,uint8_t n,uint8_t const*b,uint8_t m){ teile(a,n); teile(b,m); if(link_&&(n!=3||a[2]!=6)) abort(); if(los&&R(20)==0) return 17;      /* beim Start waere ein Fehler ein Neustart, wie in jeder Firmware */
  int st=m>9&&!memcmp(b+m-6,"FFLY",4)?b[m-1]:0; if(st>3||(st&&(b[m-2]<1||b[m-2]>100))) abort(); if(st>1&&(!light||role==ROLE_SETUP||asleep||quit)) abort(); if(link_&&st<2) abort(); ad_n=n; { int l=b[0]-1; if(b[1]!=9||l<1||l>18) abort(); if(st){ int k=l; while(k>0&&b[1+k]!=' ') k--; k--; while(k>0&&b[1+k]!=' ') k--; l=k-1; } if(l<1||l>12) abort(); ad_[0]=l; memcpy(ad_+1,b+2,l); if(!heisst(b+2,l)&&(st||l!=7||memcmp(b+2,"Firefly",7))) abort(); } akku_sig=st; sig_n+=st>1; return 0;}
uint32_t sd_ble_gap_adv_start(ble_gap_adv_params_t const*p){ int t=p->type==BLE_GAP_ADV_TYPE_ADV_IND?1:p->type==BLE_GAP_ADV_TYPE_ADV_SCAN_IND?2:0; if(!t||p->timeout||p->p_peer_addr||p->fp) abort(); if((t==1)==link_){ if(t==1&&qh_!=qt_&&conn==BLE_CONN_HANDLE_INVALID) return 18; abort(); }      /* verbunden, aber das Ereignis steht noch hinter Paketen in der Schlange */ if(t==1&&ad_n<11) abort(); if(t==1?p->interval!=338&&p->interval!=874:p->interval!=1636||akku_sig<2) abort();
  if(laeuft){ if(!hakt&&!wild) abort(); return 8; } if(R(20)==0) return 17; laeuft=t; mithoer+=t==2; return 0; }
/* Zuhoeren: starten nur, wenn es nicht laeuft, beenden nur, wenn es laeuft; nie beim Speichern, nie mit Empfang aus. sc_hakt: Beenden wurde abgelehnt */
static int sc_bad; static long horch_n, sig_z, gelernt, gruppe, pakete, aus_funk, blitze_n;
uint32_t sd_ble_gap_scan_start(ble_gap_scan_params_t const*p){ if(p->active||p->selective||p->p_whitelist||p->interval!=208||p->timeout||(p->window!=96&&p->window!=60)) abort(); if(!wild&&p->window!=(conn==BLE_CONN_HANDLE_INVALID?96:60)) abort();
  if(quit||asleep||w_lost||fl!=FL_IDLE||dirty) abort(); if(learn_st!=LE_ON&&(!(lmm.flags&1)||!id_ok(id_get(lmm.id))||bat_cut||(!light&&role!=ROLE_SETUP))) abort(); if(learn_st==LE_ON&&role!=ROLE_SETUP) abort();
  if(horcht){ if(!sc_hakt) abort(); sc_bad=1; return 8; } if(R(20)==0){ sc_bad=1; return R(2)?17:19; } horcht=p->window; horch_n++; return 0; }
uint32_t sd_ble_gap_scan_stop(void){ if(R(20)==0){ sc_hakt=horcht!=0; sc_bad=0; return 17; } if(!horcht){ if(!sc_bad) abort(); sc_bad=0; return 8; } sc_bad=horcht=sc_hakt=0; return 0; }
uint32_t sd_ble_gap_adv_stop(void){ if(R(20)==0){ hakt=1; return 17; } if(!laeuft) return 8; laeuft=hakt=0; return 0; }
uint32_t sd_ble_gap_address_get(ble_gap_addr_t*a){memset(a,1,sizeof*a);return 0;} uint32_t sd_ble_gap_address_set(uint8_t m,ble_gap_addr_t const*a){(void)m;(void)a;return 0;}
uint32_t sd_ble_gap_authenticate(uint16_t c,ble_gap_sec_params_t const*s){(void)c;(void)s;OK1;}
uint32_t sd_ble_gap_sec_params_reply(uint16_t c,uint8_t s,ble_gap_sec_params_t const*p,ble_gap_sec_keyset_t const*k){(void)c;(void)s;(void)p;(void)k;OK1;}
uint32_t sd_ble_gap_sec_info_reply(uint16_t c,ble_gap_enc_info_t const*e,ble_gap_irk_t const*i,ble_gap_sign_info_t const*s){(void)c;(void)e;(void)i;(void)s;OK1;}
uint32_t sd_ble_gap_disconnect(uint16_t c,uint8_t r){(void)c;(void)r;OK1;} uint32_t sd_ble_gap_conn_param_update(uint16_t c,ble_gap_conn_params_t const*p){(void)c;(void)p;OK1;}
uint32_t sd_ble_gatts_sys_attr_get(uint16_t c,uint8_t*p,uint16_t*l,uint32_t f){(void)c;(void)f; memset(p,7,*l); if(R(4)) *l=20; return R(5)?0:12;}
uint32_t sd_ble_gatts_sys_attr_set(uint16_t c,uint8_t const*p,uint16_t l,uint32_t f){(void)c;(void)p;(void)l;(void)f;return 0;}
uint32_t sd_ble_user_mem_reply(uint16_t c,ble_user_mem_block_t const*b){(void)c;(void)b;return 0;} uint32_t sd_ble_gattc_hv_confirm(uint16_t c,uint16_t h){(void)c;(void)h;return 0;}
uint32_t sd_flash_page_erase(uint32_t p){ if(p!=0x27)abort(); if(horcht&&!sc_hakt) abort(); if(R(4)==0)return 17; soc[sn++]=R(6)?NRF_EVT_FLASH_OPERATION_SUCCESS:NRF_EVT_FLASH_OPERATION_ERROR; return 0;}
uint32_t sd_flash_write(uint32_t*const d,uint32_t const*const s,uint32_t n){ if((uintptr_t)d!=0x27000||n*4!=sizeof(store_t))abort(); const store_t*S=(const void*)s; if(S->ms_sum!=fnv(S->ms,sizeof S->ms)||S->mp_sum!=fnv(S->mp,sizeof S->mp)||S->lm_sum!=fnv(&S->lm,sizeof S->lm)||S->lm.flags>15||S->lm.side>3||S->name_sum!=fnv(&S->nm,sizeof S->nm)||!soll_name(S->nm.s,S->nm.n)||(horcht&&!sc_hakt)) abort(); memcpy(flash,s,n*4); soc[sn++]=NRF_EVT_FLASH_OPERATION_SUCCESS; return 0;}
uint32_t sd_ble_gattc_primary_services_discover(uint16_t c,uint16_t s,ble_uuid_t const*u){(void)c;(void)s;(void)u;OK1;}
uint32_t sd_ble_gattc_characteristics_discover(uint16_t c,ble_gattc_handle_range_t const*r){(void)c;(void)r;OK1;}
uint32_t sd_ble_gattc_descriptors_discover(uint16_t c,ble_gattc_handle_range_t const*r){(void)c;(void)r;OK1;}
uint32_t sd_ble_gattc_write(uint16_t c,ble_gattc_write_params_t const*w){(void)c;(void)w;OK1;}
uint32_t sd_ble_gatts_service_add(uint8_t t,ble_uuid_t const*u,uint16_t*h){(void)t;(void)u;*h=1;return 0;}
uint32_t sd_ble_gatts_characteristic_add(uint16_t s,ble_gatts_char_md_t const*m,ble_gatts_attr_t const*a,ble_gatts_char_handles_t*h){ static uint16_t n=16; (void)s;(void)m; uint8_t t[200]; memcpy(t,a->p_value,a->init_len); h->value_handle=n++; h->cccd_handle=n++; return 0;}
uint32_t sd_ble_gatts_value_set(uint16_t c,uint16_t h,ble_gatts_value_t*v){(void)c; if(h==h_log.value_handle&&v->len!=96) abort(); uint8_t t[200]; memcpy(t,v->p_value,v->len); return 0;}
static int zeit_ok(unsigned at){ return !(at&0xC000)&&(at&0x7FF)<1440; }
uint32_t sd_ble_gatts_hvx(uint16_t c,ble_gatts_hvx_params_t const*p){(void)c; uint8_t t[20]; memcpy(t,p->p_data,*p->p_len); OK1;}
/* Ein Paket: eigene, fremde, kaputte */
static void paket(ble_evt_t*e){ ble_gap_evt_adv_report_t*a=&e->evt.gap_evt.params.adv_report; uint8_t d[64]; int n=0; static uint8_t ty=7,wert; e->header.evt_id=BLE_GAP_EVT_ADV_REPORT; pakete++;
  if(R(4)==0) for(n=0;n<31;n++) d[n]=(uint8_t)rand(); else { if(R(2)){ d[n++]=2; d[n++]=1; d[n++]=6; } while(R(4)==0&&n<8) d[n++]=0; int L=n; d[n++]=11+R(4); d[n++]=0xFF; d[n++]=4; d[n++]=0x0F; if(R(3)==0) ty=R(4)?(uint8_t[]){1,7,7,7,8,9}[R(6)]:R(256); d[n++]=ty; d[n++]=R(50)?0xCC:R(256);
    if(R(4)) memcpy(d+n,lmm.id,4); else for(int i=0;i<4;i++) d[n+i]=R(3)?R(256):R(2)*255; n+=4; d[n++]=R(256); d[n++]=R(8)?0x42:R(256); if(R(5)==0) wert=R(4)?(uint8_t[]){0,1,0x10,0x20,0x30,2}[R(6)]:R(256); d[n++]=wert; while(n<=L+d[L]) d[n++]=R(256); if(R(20)==0) d[L]=R(256); }
  if(n>31) n=31; if(R(20)==0) n=R(32); a->dlen=n; a->rssi=-(int)R(110); memcpy(a->data,d,31); }
/* Ein Paket darf nur Signal und Modus aendern, nie Licht, Verbindung oder Rolle */
static void probe(void){ static union { ble_evt_t e; uint8_t b[80]; } x; paket(&x.e); if(R(2)){ ble_gap_evt_adv_report_t*r=&x.e.evt.gap_evt.params.adv_report; uint8_t z[13]={12,0xFF,4,0x0F,(uint8_t)(7+R(3)),0xCC,0,0,0,0,(uint8_t)(R(4)<<5),0x42,(uint8_t)(R(2)?R(5):R(4)<<4|R(2))}; memcpy(z+6,lmm.id,4); memcpy(r->data,z,13); r->dlen=13; } int a[]={light,preview,quit,asleep,conn,adv_on,role,want_role,bat_cut,w_lost,show,pairing,by_watch,ext_on,tap_n,off_check}, m=cur_mode, s0=scan_on, sig=sig_on(); uint32_t t=t_on, u=t_use;
  on_ble(&x.e); int b[]={light,preview,quit,asleep,conn,adv_on,role,want_role,bat_cut,w_lost,show,pairing,by_watch,ext_on,tap_n,off_check}; if(memcmp(a,b,sizeof a)||t!=t_on||u!=t_use) abort(); if(m!=cur_mode){ gruppe++; if(!(lmm.flags&8)||!light||!s0||cur_mode>=cfg.mode_count) abort(); } if(sig_on()&&!sig){ if(!light||!(lmm.flags&1)||!s0||bat_cut) abort(); aus_funk++; } }
int main(int ac,char**av){ srand(ac>1?atoi(av[1]):1); long N=ac>2?atol(av[2]):600000; for(int i=0;i<1024;i++) flash[i]=R(3)?0xFFFFFFFFu:(uint32_t)rand(); if(R(2)){ cfg_t*f=(void*)&flash[19]; f->ver=1+R(2); flash[18]=CFG_MAGIC; flash[36]=fnv(f,68); } if(R(2)) flash[63]=fnv(&flash[41],88);
  if(R(2)){ store_t*S=(void*)flash; int n=R(7); memset(S->ms,0,sizeof S->ms); for(int i=0;i<n;i++) S->ms[i]=(stat_t){(uint16_t)(1000+i),(uint16_t)R(2000),(uint16_t)(R(1440)|R(8)<<11),(uint16_t)(1+(R(2)?R(400):65000+R(535))),(uint16_t)(R(2)?R(400):59000+R(1001)),(uint16_t)R(60001),0}; S->ms_sum=fnv(S->ms,sizeof S->ms); }
  if(R(2)){ store_t*S=(void*)flash; int n=R(67); memset(S->mp,0,sizeof S->mp); for(int i=0;i<n;i++) S->mp[i]=(part_t){(uint16_t)R(2000),(uint16_t)(R(1440)|R(8)<<11),(uint16_t)(1+R(300)),(uint8_t)R(256),(uint8_t)R(5)}; S->mp_sum=fnv(S->mp,sizeof S->mp); }
  if(R(2)){ store_t*S=(void*)flash; memset(&S->lm,0,sizeof S->lm); S->lm.flags=R(16)|1; S->lm.side=R(4); for(int i=0;i<4;i++) S->lm.id[i]=R(256); S->lm_sum=fnv(&S->lm,sizeof S->lm); }
  if(R(2)){ store_t*S=(void*)flash; memset(&S->nm,0,sizeof S->nm); S->nm.n=R(8)?R(13):R(256); for(int i=0;i<15;i++) S->nm.s[i]=R(20)?'a'+R(26):R(256); S->name_sum=fnv(&S->nm,sizeof S->nm); } start_f=!R(3);
  wild=!R(4); int oft=60; long stuecke=0,messung=0,taub=0,modi=0; app_init(); los=1; start_f=0; long dimm=0,fahr=0,ride_ok=1,kop[3]={0},pads=0,abos=0,ladt=0,cmds=0,okc=0,rdy=0;
  static const uint16_t ids[]={BLE_GAP_EVT_CONNECTED,BLE_GAP_EVT_DISCONNECTED,BLE_GAP_EVT_SEC_PARAMS_REQUEST,BLE_GAP_EVT_SEC_INFO_REQUEST,BLE_GAP_EVT_AUTH_STATUS,BLE_GAP_EVT_CONN_SEC_UPDATE,BLE_GATTC_EVT_PRIM_SRVC_DISC_RSP,BLE_GATTC_EVT_CHAR_DISC_RSP,BLE_GATTC_EVT_DESC_DISC_RSP,BLE_GATTC_EVT_WRITE_RSP,BLE_GATTC_EVT_HVX,BLE_GATTS_EVT_WRITE,BLE_GATTS_EVT_TIMEOUT};
  for(long k=0;k<N;k++){ if(R(3)==0){ uint8_t*b=q[qh_++%64].b; memset(b,0,80); for(int i=4;i<71;i++) b[i]=R(2)?(uint8_t)rand():(uint8_t)R(4); ble_evt_t*e=(void*)b; e->header.evt_id=ids[R(13)]; if(R(3)==0) e->header.evt_id=BLE_GATTS_EVT_WRITE; if((horcht&&R(3))||R(50)==0){ paket(e); if(R(100)==0) for(int j=R(30);j>0;j--){ uint8_t*z=q[qh_++%64].b; memset(z,0,80); paket((void*)z); } }
      if(e->header.evt_id==BLE_GAP_EVT_CONNECTED&&conn!=BLE_CONN_HANDLE_INVALID) e->header.evt_id=BLE_GATTC_EVT_HVX; if(e->header.evt_id==BLE_GAP_EVT_DISCONNECTED&&R(20)) e->header.evt_id=BLE_GATTC_EVT_WRITE_RSP;
      if(pairing==1&&role==ROLE_PHONE&&conn!=BLE_CONN_HANDLE_INVALID&&R(20)==0) e->header.evt_id=BLE_GAP_EVT_AUTH_STATUS; if(e->header.evt_id==BLE_GAP_EVT_AUTH_STATUS&&R(2)) e->evt.gap_evt.params.auth_status.auth_status=0,e->evt.gap_evt.params.auth_status.bonded=1;
      if(e->header.evt_id==BLE_GAP_EVT_SEC_INFO_REQUEST&&R(2)) e->evt.gap_evt.params.sec_info_request.master_id=store.s.bond[role&1].key.master_id; if(e->header.evt_id==BLE_GAP_EVT_CONN_SEC_UPDATE&&R(2)) e->evt.gap_evt.params.conn_sec_update.conn_sec.sec_mode.lv=2;
      ble_gattc_evt_t*g=&e->evt.gattc_evt; if(R(4)) g->gatt_status=0;
      if(e->header.evt_id==BLE_GATTC_EVT_PRIM_SRVC_DISC_RSP) g->params.prim_srvc_disc_rsp.count=1; else if(e->header.evt_id==BLE_GATTC_EVT_CHAR_DISC_RSP){ g->params.char_disc_rsp.count=1+R(3); for(int i=0;i<g->params.char_disc_rsp.count;i++) g->params.char_disc_rsp.chars[i].uuid=uuid[1+i]; } else if(e->header.evt_id==BLE_GATTC_EVT_DESC_DISC_RSP){ g->params.desc_disc_rsp.count=1+R(4); for(int i=0;i<g->params.desc_disc_rsp.count;i++){ g->params.desc_disc_rsp.descs[i].uuid.uuid=0x2902; g->params.desc_disc_rsp.descs[i].uuid.type=1; } }
      else if(e->header.evt_id==BLE_GATTC_EVT_HVX){ ble_gattc_evt_hvx_t*x=&g->params.hvx; x->len=R(21); x->handle=h_val[R(2)?1:3]; if(x->handle==h_val[1]) x->len=8; else if(!resp_n&&R(2)) memcpy(x->data,req,5); }
      else if(e->header.evt_id==BLE_GATTS_EVT_WRITE){ ble_gatts_evt_write_t*w=&e->evt.gatts_evt.params.write; w->len=R(21); uint16_t H[6]={h_bas.cccd_handle,h_bas.cccd_handle,h_cmd.value_handle,h_cmd.value_handle,h_status.cccd_handle,h_csc.cccd_handle}; w->handle=H[R(6)]; if(R(2)) w->data[0]=1; static const uint8_t C[]={2,3,4,0x10,0x11,0x12,0x21,0x30,0x20,0x31,0x32,0x33,0x35,0x36,0x37,0x38,0x38,0x39,0x3A,0x3B,0x3B}; if(R(8)) w->data[0]=C[R(21)]; if(w->data[0]==0x38&&R(4)){ w->len=7; w->data[1]=R(5)?R(16)|1:R(20); w->data[2]=R(5)?R(4):R(9); if(R(4)) memcpy(w->data+3,R(3)?lmm.id:(uint8_t*)"\1\2\3\4",4); else if(R(3)==0) memset(w->data+3,R(2)*255,4); } if(w->data[0]==0x39&&R(4)){ w->len=2; w->data[1]=R(3)!=0; } if(w->data[0]==0x3A&&R(4)){ w->len=2; w->data[1]=R(4)?R(4)<<4|R(2):R(256); } if(w->data[0]==0x37&&R(2)) w->len=1; if(w->data[0]==0x36&&R(2)) w->len=1; if(w->data[0]==0x35&&R(3)){ w->len=2; w->data[1]=R(4)?R(22):17; } if(w->data[0]==0x3B&&R(6)){ int l=R(6)?R(13):R(20), i=0; static const char*const W[]={"DFU","dFu","Lumos","LMM","ffPVT","\xc3\xbc","\xf0\x9f\x9a\xb2","\xe6\x97\xa5","\xed\xa0\x80","\xc0\x80"," ","\x7f","\xc2\x85"}; while(i<l) w->data[1+i++]="abcdefgh XYZ0123"[R(16)]; if(R(3)==0&&l){ const char*x=W[R(3)?5+R(3):R(13)]; int k=strlen(x), p=R(l); if(p+k<=l) memcpy(w->data+1+p,x,k); } w->len=l+1; } if(w->data[0]==0x31&&R(2)){ w->len=5; uint32_t t=R(604800); memcpy(w->data+1,&t,4); } if(w->data[0]==3&&R(2)) w->len=16; if(w->data[0]==0x32&&R(3)){ w->len=2+4*(1+R(4)); w->data[1]=R(4)?R(8):R(256); } if(w->data[0]==0x33&&R(4)){ w->len=10; w->data[1]=R(3)?R(12):R(140); if(R(4)) for(int i=0;i<(w->data[1]>128?128:w->data[1]);i++){ plan[i].on=R(30000); plan[i].off=plan[i].on+1+R(2000); } uint32_t b=clock0+ticks/32-R(900000); uint16_t l=R(3)?33000+R(31000):R(65536); memcpy(w->data+2,&b,4); memcpy(w->data+6,&l,2); uint16_t c=w->data[1]>128?0:crc16((uint8_t*)plan,w->data[1]*4u); w->data[8]=c; w->data[9]=c>>8; if(l&&l<=PLAN_LEN&&w->data[1]<=128) plans++; } if(w->data[0]==0x11&&R(2)){ stage.ver=3; uint16_t c=crc16((uint8_t*)&stage,sizeof stage); w->len=3; w->data[1]=c; w->data[2]=c>>8; } if(role==ROLE_SETUP&&w->handle==h_cmd.value_handle) cmds++; } }
    if(R(200)==0) down=!down; if(R(400)==0) lader=!lader; if(R(3000)==0) ticks+=R(90000)*32; if(R(5000)==0) volt=650+R(300); ticks+=R(3)==0?1+R(R(100)?2:3000):0; static uint32_t zuletzt; static int lag; app_poll();
    if(R(8)==0) probe();
    { static int sturm; if(R(3000)==0) sturm=R(3)?0:1+R(6);                    /* Sturm: zwei Werte wechseln sich staendig ab, sonst passiert wenig */
      if(sturm&&light&&!quit&&R(sturm)==0){ static const uint8_t W[8]={0,1,0x10,0x20,0x30,0x11,0x21,0x31}; static int a,b; if(R(400)==0){ a=R(8); b=R(8); } static union { ble_evt_t e; uint8_t b[80]; } y; memset(&y,0,sizeof y); y.e.header.evt_id=BLE_GAP_EVT_ADV_REPORT; ble_gap_evt_adv_report_t*r=&y.e.evt.gap_evt.params.adv_report; uint8_t z[13]={12,0xFF,4,0x0F,(uint8_t)(R(20)?7:9),0xCC,0,0,0,0,0,0x42,W[R(2)?a:b]}; memcpy(z+6,lmm.id,4); memcpy(r->data,z,13); r->dlen=13; r->rssi=-50; on_ble(&y.e); } }
   
    if(zuletzt!=ticks){ zuletzt=ticks; lag=horcht&&!sc_hakt&&scan_want()!=horcht?lag+1:0;
    if(lag>3) abort(); } 
   
    if(!sc_hakt&&scan_on!=horcht) abort();
    if(!soll_name(own_name.s,own_name.n)) abort(); for(int i=own_name.n;i<15;i++) if(own_name.s[i]) abort();
    if(!(name_new&1)&&!heisst(gap_+1,gap_[0])) abort();
    if(!(name_new&2)&&laeuft&&!heisst(ad_+1,ad_[0])) abort();
    { static name_t alt; if(memcmp(&alt,&own_name,sizeof alt)){ alt=own_name; tauf++; } if(role==ROLE_SETUP&&last_cmd==0x3B&&!last_ok) tauf_nein++; name_oft+=own_name.n!=0; }
    if(scan_on&&(conn==BLE_CONN_HANDLE_INVALID?96:60)!=scan_on&&lag>2) abort();
    if(lv[3]+lv[4]>100) abort();
    if(lmm.flags>15||lmm.side>3) abort();
    if(hrd_all>65535||hrd_own>hrd_all||hrd_weak>65535) abort();
   
    if(sig_turn<0||sig_turn>3||sig_brake<0||sig_brake>1) abort();
    if(sig_on()&&(bat_cut||(!light&&role!=ROLE_SETUP))) abort();   /* asleep: bis der Mac getrennt ist, darf er noch testen */
    { /* Blitzgrenze am Ausgang: heller nach dunkler, ohne dass Modus, Anzeige, Rolle oder Verbindung sich geaendert haben, hoechstens 3 mal in 32 Schritten */
      static int pb[3],pl[3],ps[13],tief[3]; static lmm_t lm_alt; static int gv, los; static uint32_t fr[3][3],lt,rs,ls,rw[4],lw[4]; int cur[13]={tap_n,light,preview,quit,conn,role,cur_mode,show,dim,bat_cut,asleep,want_role,show_n}, gl=!memcmp(cur,ps,sizeof cur)&&!von_hand&&!(role==ROLE_SETUP&&!last_cmd&&ticks-t_setup<8)&&!memcmp(&lm_alt,&lmm,sizeof lmm); memcpy(ps,cur,sizeof ps); lm_alt=lmm; von_hand=0;
      if(ticks<lt||!los) for(int g=0;g<3;g++) for(int i=0;i<3;i++) fr[g][i]=ticks-1000;
      if(ticks<lt||!los){ rs=ls=ticks-1000; for(int i=0;i<4;i++) rw[i]=lw[i]=ticks-1000; }
      const mode_t*m=preview?&pv:light?&cfg.m[cur_mode]:NULL;
      for(int g=0;g<3;g++){ int k=g?g+2:1, b=m?level_now(m,k,ticks-t_fx):0; if(b!=pb[g]) for(int i=0;i<3;i++) fr[g][i]=ticks-1000;   /* der Modus blinkt oder pulsiert selbst: neu zaehlen */
        if(lv[k]<pl[g]) tief[g]=1; if(lv[k]>pl[g]&&tief[g]){ tief[g]=0; if(gl&&gv&&b==pb[g]&&!show){ blitze_n++; if(ticks-fr[g][0]<32) abort(); fr[g][0]=fr[g][1]; fr[g][1]=fr[g][2]; fr[g][2]=lt; } } pb[g]=b; pl[g]=lv[k]; }
      if(sig_turn){ if(ticks-ls>=96) rs=ticks; ls=ticks; if(ticks-rs>600*32+8) abort(); int t=sig_turn; if(ticks-lw[t]>=96) rw[t]=ticks; lw[t]=ticks; if(ticks-rw[t]>(t==3?600u:45u)*32+8) abort(); }
      gv=ticks!=lt?gl:gv&&gl; lt=ticks; los=1; }
    if(sig_brake&&ticks-t_brake>80) abort();
    if(learn_st==LE_ON&&(role!=ROLE_SETUP&&want_role!=ROLE_SETUP||ticks-t_learn>60*32)) abort();
    for(int i=1;i<8;i++)
    if(hrd[i].n&&(!hrd[i-1].n||(int32_t)(hrd[i-1].t-hrd[i].t)<0)) abort();
    sig_z+=sig_on(); gelernt+=learn_st==LE_OK; okc+=last_ok; rdy+=anc==A_READY; pads+=pad_on; abos+=bas_attr_n!=0; kop[pairing]++; if(dim<DIM_MIN||dim>100||dim_to<DIM_MIN||dim_to>100) abort(); dimm+=dim<100; for(int i=0;i<RIDES;i++) if(ride[i].at&0xC000||(ride[i].at&0x7FF)>1439||(i&&ride[i].min&&!ride[i-1].min&&ride_ok)) abort(); fahr+=ride[0].min!=0;
    for(int i=0;i<RIDES;i++) if(!zeit_ok(mpart[i].at)||mpart[i].slot>4||(i&&mpart[i].min&&!mpart[i-1].min)||(!mpart[i].min&&(mpart[i].day|mpart[i].at|mpart[i].id|mpart[i].slot))) abort();
    for(int i=0;i<STATS;i++){ stat_t*x=&mstat[i]; if(!zeit_ok(x->at)||x->rsv||x->m_min>60000||x->m_used>60000||(i&&x->min&&!x[-1].min)||(!x->min&&(x->id|x->day|x->at|x->m_min|x->m_used))) abort(); for(int j=0;j<i;j++) if(x->min&&mstat[j].id==x->id) abort(); messung+=x->m_min!=0; }
    stuecke+=mpart[0].min!=0; modi+=mstat[1].min!=0; if(span.base<0||span.base>1000||span.sec>600000000u) abort();
    { static int alt; if(!wild&&laeuft==1&&!adv_on&&!hakt) abort(); if(laeuft==2&&!ext_on&&!hakt) abort(); if(adv_on&&laeuft!=1&&!link_) abort(); if(ext_on&&(laeuft!=2||!link_)) abort();
      int falsch=laeuft==2&&!hakt&&(!light||role==ROLE_SETUP||asleep); alt=falsch?alt+1:0; if(alt>400) abort(); int soll_an=!link_&&awake&&!quit&&role==want_role; taub=soll_an&&laeuft!=1?taub+1:0; if(taub>2000) abort(); } ladt+=bas_sub&&resumed;
    if(quit){ quit=0; down=0; ticks=0; learn_st=LE_NO; memset(hrd,0,sizeof hrd); } if(R(3000)==0) oft=R(3)?6000:60; if(role!=ROLE_SETUP&&R(oft)==0) setup_enter(); if(R(3000)==0){ want_role=base_role(); learn_st=LE_NO; sig_end(); render(); von_hand=1; }
    if(cfg.mode_count<1||cfg.mode_count>5||cfg.start_mode>=cfg.mode_count||cur_mode>=5||cfg.trigger>1) abort(); { int p=bat_percent(); if((p<1||p>100)&&p!=255) abort(); if(show==SH_BAT&&(show_n<0||show_n>10)) abort(); unsigned u=rate(); if(u<30||u>900) abort(); for(int i=0;i<5;i++) if(lv[i]>100||(show&&!sig_on()&&lv[i]>10)) abort(); day_t e; int z=predict(1+R(40000),&e); if(z<-1||z>100) abort(); shows+=show!=0; uses+=today_load!=0; offs+=asleep; if(asleep&&(light||preview)) abort(); if(asleep&&!show&&(lv[0]|lv[1]|lv[2]|lv[3]|lv[4])) abort(); } for(int i=0;i<5;i++) for(int j=0;j<5;j++) if(cfg.m[i].level[j]>100||(cfg.m[i].fx[j]&15)>10||cfg.m[i].speed[j]<5||cfg.m[i].speed[j]>160) abort(); }
  printf("OK: %ld Runden, %ld Mac-Befehle, %ld Runden mit Erfolg, %ld Runden iPhone bereit, %d Plaene, %ld Anzeige, %ld Verbrauch, %ld ganz aus, %ld Pad, %ld Abo, %ld Abo wieder da, %ld/%ld koppeln, %ld gedimmt, %ld Fahrten, %ld Stuecke, %ld Modi, %ld gemessen, %ld mal Akku-Signal, %ld mal zum Mithoeren, %ld mal zugehoert, %ld Pakete, %ld Runden Signal, %ld gelernt, %ld Gruppe, %ld aus dem Funk, %ld Blitze, %ld mal umbenannt, %ld Runden abgelehnt, %ld Runden mit Namen\n",N,cmds,okc,rdy,plans,shows,uses,offs,pads,abos,ladt,kop[1],kop[2],dimm,fahr,stuecke,modi,messung,sig_n,mithoer,horch_n,pakete,sig_z,gelernt,gruppe,aus_funk,blitze_n,tauf,tauf_nein,name_oft); return 0; }
