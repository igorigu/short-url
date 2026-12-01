import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { Router } from '@angular/router';
import { catchError, EMPTY, Observable } from 'rxjs';
import { environment } from '../../environments/environment';

export interface ShortenResponse {
  shortUrl: string;
  shortCode: string;
  statsKey: string;
  expiresAt: string;
  minutes: number;
}

export interface CountItem {
  name: string;
  clicks: number;
  percent: number;
}

export interface LinkStats {
  shortUrl: string;
  originalUrl: string;
  createdAt: string;
  expiresAt: string;
  expired: boolean;
  totalClicks: number;
  uniqueVisitors: number;
  botClicks: number;
  firstClickAt: string | null;
  lastClickAt: string | null;
  averagePerDay: number;
  peakHour: number | null;
  clicksByDay: { date: string; clicks: number; visitors: number }[];
  clicksByHour: { hour: number; clicks: number }[];
  devices: CountItem[];
  browsers: CountItem[];
  operatingSystems: CountItem[];
  referrers: CountItem[];
}

@Injectable({
  providedIn: 'root'
})
export class UrlService {
  private apiUrl = environment.apiUrl;

  constructor(
    private http: HttpClient,
    private router: Router
  ) { }

  shortenUrl(url: string, minutes?: number | null): Observable<ShortenResponse> {
    const body: { url: string; minutes?: number } = { url };
    if (minutes != null) {
      body.minutes = minutes;
    }
    return this.http.post<ShortenResponse>(`${this.apiUrl}/shorten`, body);
  }

  getStats(shortCode: string, key: string): Observable<LinkStats> {
    return this.http.get<LinkStats>(
      `${this.apiUrl}/${encodeURIComponent(shortCode)}/stats`,
      { params: { key } }
    );
  }

  reportUrl(shortCode: string, key: string): string {
    const params = new URLSearchParams({ key });
    return `${this.apiUrl}/${encodeURIComponent(shortCode)}/report?${params}`;
  }

  /** Imagem do QR Code do link. Quem lê o QR conta como "QR Code" nas estatísticas. */
  qrUrl(shortCode: string, format: 'svg' | 'png' = 'svg', download = false): string {
    const params = new URLSearchParams({ format });
    if (download) {
      params.set('download', 'true');
    }
    return `${this.apiUrl}/${encodeURIComponent(shortCode)}/qr?${params}`;
  }

  getOriginalUrl(shortCode: string): Observable<string> {
    return this.http.get(`${this.apiUrl}/${shortCode}`, { responseType: 'text' }).pipe(
      catchError((error: HttpErrorResponse) => {
        if (error.status === 404 || error.status === 410) {
          this.router.navigate(['/expired']);
        }
        return EMPTY;
      })
    );
  }
}
